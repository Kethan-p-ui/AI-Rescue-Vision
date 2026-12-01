"""Glue: live detection session, event creation (image capture + DB + alerts), image/video processing."""
import json
import threading
import time
import uuid
from pathlib import Path

import cv2

from .detector import Detector, annotate
from .gps_service import exif_gps, telemetry_at, unavailable
from .tracker import EventGate, SimpleIoUTracker
from .utils import maps_link, now_iso, valid_coords


# ----------------------------------------------------------------------------- events
class EventService:
    def __init__(self, db, cfg, alerts, bus):
        self.db, self.cfg, self.alerts, self.bus = db, cfg, alerts, bus

    def _save(self, path: Path, img):
        path.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(path), img, [cv2.IMWRITE_JPEG_QUALITY, 90])

    def create(self, *, frame, annotated, dets, location, source_label, source_kind, mode, notify, settings, track_id=None):
        best = max(dets, key=lambda d: d["conf"])
        loc = location or unavailable()
        has = valid_coords(loc.get("latitude"), loc.get("longitude"))
        eid = self.db.insert_event(
            track_id=track_id if track_id is not None else best.get("track_id"), person_count=len(dets),
            confidence_pct=round(best["conf"] * 100, 2), bbox_json=json.dumps([round(v, 1) for v in best["bbox"]]),
            camera_source=source_label, source_kind=source_kind, mode=mode, detected_at=now_iso(),
            latitude=loc["latitude"] if has else None, longitude=loc["longitude"] if has else None,
            location_accuracy=loc.get("accuracy"), location_source=loc.get("source", "none"),
            location_type=loc.get("location_type", "unavailable") if has else "unavailable",
            location_timestamp=loc.get("timestamp"), maps_link=maps_link(loc["latitude"], loc["longitude"]) if has else None,
            alert_status="pending")
        det_id = f"SAR-{eid:04d}"
        rel = Path("detections") / det_id
        base = self.cfg.storage_dir
        self._save(base / rel / "annotated.jpg", annotated)
        paths = {"image_path": str(rel / "annotated.jpg")}
        kinds = [("annotated", paths["image_path"])]
        if settings.get("save_original"):
            self._save(base / rel / "original.jpg", frame)
            paths["original_path"] = str(rel / "original.jpg")
            kinds.append(("original", paths["original_path"]))
        if settings.get("save_crop"):
            x1, y1, x2, y2 = (max(int(v), 0) for v in best["bbox"])
            crop = frame[y1:y2, x1:x2]
            if crop.size:
                self._save(base / rel / "crop.jpg", crop)
                paths["crop_path"] = str(rel / "crop.jpg")
                kinds.append(("crop", paths["crop_path"]))
        self.db.update_event(eid, **paths)
        ts = now_iso()
        for k, p in kinds:
            self.db.execute("INSERT INTO captured_images(event_id,kind,path,created_at) VALUES(?,?,?,?)", (eid, k, p, ts))
        for d in dets:
            b = d["bbox"]
            self.db.execute("INSERT INTO detected_persons(event_id,track_id,confidence_pct,x1,y1,x2,y2) VALUES(?,?,?,?,?,?,?)",
                            (eid, d.get("track_id"), round(d["conf"] * 100, 2), *b))
        if has:
            self.db.execute("INSERT INTO gps_locations(event_id,latitude,longitude,accuracy,altitude,source,location_type,timestamp)"
                            " VALUES(?,?,?,?,?,?,?,?)", (eid, loc["latitude"], loc["longitude"], loc.get("accuracy"), loc.get("altitude"),
                                                         loc["source"], loc["location_type"], loc.get("timestamp") or ts))
        self.bus.publish({"type": "detection", "detection_id": det_id, "confidence_pct": round(best["conf"] * 100, 2),
                          "person_count": len(dets), "has_location": has})
        self.alerts.submit(eid, notify)
        return det_id


# ----------------------------------------------------------------------------- live session
class DetectionSession:
    def __init__(self, db, cfg, events, locs, bus, detector_factory=Detector, source_factory=None):
        from .camera import VideoSource
        self.db, self.cfg, self.events, self.locs, self.bus = db, cfg, events, locs, bus
        self.detector_factory, self.source_factory = detector_factory, source_factory or VideoSource
        self._thread, self._stop, self._paused = None, threading.Event(), threading.Event()
        self._lock = threading.Lock()
        self.reset_stats()
        self.latest_frame = self.latest_dets = self.latest_jpeg = None

    def reset_stats(self):
        self.stats = {"state": "stopped", "error": None, "source": None, "camera_status": "idle", "persons_visible": 0,
                      "unique_tracked": 0, "fps": 0.0, "inference_ms": 0.0, "latest_confidence": None, "events_created": 0,
                      "frames": 0, "device": None, "tiled": False}

    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self, kind, value):
        if self.running:
            raise RuntimeError("Detection is already running")
        self.reset_stats()
        self._stop.clear()
        self._paused.clear()
        self.stats.update(state="starting", source=f"{'Webcam ' + str(value) if kind == 'webcam' else 'Stream'}")
        self._thread = threading.Thread(target=self._run, args=(kind, value), daemon=True)
        self._thread.start()

    def pause(self):
        self._paused.set()
        self.stats["state"] = "paused"

    def resume(self):
        self._paused.clear()
        self.stats["state"] = "running"

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=10)
        self.stats["state"] = "stopped"
        self.stats["camera_status"] = "idle"
        self.latest_jpeg = None

    def _fail(self, msg):
        self.stats.update(state="error", error=msg)

    def _run(self, kind, value):
        try:
            det = self.detector_factory(self.cfg.model_path)
            self.stats["device"] = getattr(det, "device", None)
        except Exception as e:
            self._fail(str(e))
            return
        src = self.source_factory(kind, value).start()
        self.stats.update(state="running", source=getattr(src, "label", self.stats["source"]))
        gate, ioutrk = EventGate(), SimpleIoUTracker()
        cfg, cfg_t, fps = {}, 0.0, None
        try:
            while not self._stop.is_set():
                if self._paused.is_set():
                    time.sleep(0.1)
                    continue
                frame = src.read(timeout=1.0)
                self.stats["camera_status"] = src.status
                if frame is None:
                    continue
                if time.time() - cfg_t > 1.0:
                    cfg, cfg_t = self.db.all_settings(), time.time()
                    gate.configure(cfg["min_consecutive_frames"], cfg["alert_cooldown_seconds"], cfg["realert_seconds"])
                tiled = bool(cfg["tiled_inference"])
                t0 = time.perf_counter()
                dets = det.detect(frame, cfg["confidence_threshold"], int(cfg["imgsz"]), track=not tiled, tiled=tiled)
                infer_ms = (time.perf_counter() - t0) * 1000
                if tiled:
                    dets = ioutrk.update(dets)
                new = gate.update(dets, time.time())
                annotated = annotate(frame, dets)
                ok, buf = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 80])
                with self._lock:
                    self.latest_frame, self.latest_dets = frame, dets
                    if ok:
                        self.latest_jpeg = buf.tobytes()
                inst = 1.0 / max(time.perf_counter() - t0, 1e-6)
                fps = inst if fps is None else 0.9 * fps + 0.1 * inst
                self.stats.update(persons_visible=len(dets), unique_tracked=gate.unique_count, fps=round(fps, 1),
                                  inference_ms=round(infer_ms, 1), tiled=tiled, frames=self.stats["frames"] + 1,
                                  latest_confidence=round(max((d["conf"] for d in dets), default=0) * 100, 1) or self.stats["latest_confidence"])
                if new:
                    self._create(frame, annotated, dets, new, cfg, src)
        except Exception as e:
            self._fail(f"{e.__class__.__name__}: {e}")
        finally:
            src.stop()  # releases the camera
            if self.stats["state"] != "error":
                self.stats["state"] = "stopped"
            self.stats["camera_status"] = "idle"

    def _create(self, frame, annotated, dets, new, cfg, src):
        best_new = max(new, key=lambda d: d["conf"])
        h, w = frame.shape[:2]
        loc = self.locs.resolve(cfg, bbox=best_new["bbox"], frame_size=(w, h))
        self.events.create(frame=frame, annotated=annotated, dets=dets, location=loc, source_label=getattr(src, "label", "camera"),
                           source_kind="live", mode=cfg["mode"], notify=bool(cfg["auto_alert"]), settings=cfg, track_id=best_new["track_id"])
        self.stats["events_created"] += 1

    def capture_now(self):
        with self._lock:
            frame, dets = self.latest_frame, self.latest_dets
        if frame is None or not dets:
            raise LookupError("No person is currently detected")
        cfg = self.db.all_settings()
        h, w = frame.shape[:2]
        best = max(dets, key=lambda d: d["conf"])
        loc = self.locs.resolve(cfg, bbox=best["bbox"], frame_size=(w, h))
        det_id = self.events.create(frame=frame, annotated=annotate(frame, dets), dets=dets, location=loc, source_label=self.stats["source"],
                                    source_kind="live-manual", mode=cfg["mode"], notify=bool(cfg["auto_alert"]), settings=cfg)
        self.stats["events_created"] += 1
        return det_id


# ----------------------------------------------------------------------------- uploaded media
IMAGE_EXT, VIDEO_EXT = {".jpg", ".jpeg", ".png"}, {".mp4", ".avi", ".mov"}
MAX_IMAGE_MB, MAX_VIDEO_MB = 25, 500


def normalize_telemetry(rec: dict) -> dict:
    g = lambda *keys: next((rec[k] for k in keys if rec.get(k) is not None), None)
    return {"t": float(g("t", "time_s", "time") or 0), "latitude": g("latitude", "lat"), "longitude": g("longitude", "lon", "lng"),
            "altitude_agl_m": g("altitude_agl_m", "alt_agl", "altitude"), "yaw_deg": g("yaw_deg", "yaw", "heading"),
            "pitch_down_deg": g("pitch_down_deg", "pitch_down", "pitch"), "hfov_deg": g("hfov_deg", "hfov")}


def process_image(path, settings, detector, events, locs, notify=False):
    img = cv2.imread(str(path))
    if img is None:
        raise ValueError("File is not a readable image")
    t0 = time.perf_counter()
    dets = detector.detect(img, settings["confidence_threshold"], int(settings["imgsz"]), track=False, tiled=bool(settings["tiled_inference"]))
    ms = round((time.perf_counter() - t0) * 1000, 1)
    annotated = annotate(img, dets)
    return img, annotated, dets, ms


class VideoJobs:
    def __init__(self, db, cfg, events, locs, detector_factory=Detector):
        self.db, self.cfg, self.events, self.locs, self.factory = db, cfg, events, locs, detector_factory
        self.jobs, self._lock = {}, threading.Lock()

    def start(self, video_path, track=None, notify=False, label="uploaded video"):
        if any(j["state"] == "running" for j in self.jobs.values()):
            raise RuntimeError("Another video is already being processed")
        jid = uuid.uuid4().hex[:12]
        self.jobs[jid] = {"id": jid, "state": "running", "progress": 0.0, "frames": 0, "total_frames": 0, "max_persons": 0,
                          "unique_tracked": 0, "events": [], "output": None, "error": None, "started": time.time()}
        threading.Thread(target=self._run, args=(jid, Path(video_path), track or [], notify, label), daemon=True).start()
        return jid

    def _run(self, jid, path, track, notify, label):
        job, cap, writer = self.jobs[jid], cv2.VideoCapture(str(path)), None
        try:
            if not cap.isOpened():
                raise ValueError("Cannot open video")
            fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
            total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            job["total_frames"] = total
            out = self.cfg.storage_dir / "videos" / f"{jid}.mp4"
            for codec in ("avc1", "mp4v"):
                writer = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*codec), fps, (w, h))
                if writer.isOpened():
                    break
            cfg = self.db.all_settings()
            det = self.factory(self.cfg.model_path)
            gate = EventGate(cfg["min_consecutive_frames"], cfg["alert_cooldown_seconds"], cfg["realert_seconds"])
            tiled, ioutrk, idx = bool(cfg["tiled_inference"]), SimpleIoUTracker(), 0
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                dets = det.detect(frame, cfg["confidence_threshold"], int(cfg["imgsz"]), track=not tiled, tiled=tiled)
                if tiled:
                    dets = ioutrk.update(dets)
                t_sec = idx / fps
                new = gate.update(dets, t_sec)
                annotated = annotate(frame, dets)
                writer.write(annotated)
                if new:
                    best = max(new, key=lambda d: d["conf"])
                    tel = telemetry_at(track, t_sec)
                    loc = self.locs.resolve(cfg, telemetry=tel, bbox=best["bbox"], frame_size=(w, h)) if tel else self.locs.for_upload(cfg)
                    job["events"].append(self.events.create(frame=frame, annotated=annotated, dets=dets, location=loc,
                                                           source_label=f"{label} @ {t_sec:.1f}s", source_kind="video", mode=cfg["mode"],
                                                           notify=notify, settings=cfg, track_id=best["track_id"]))
                idx += 1
                job.update(frames=idx, max_persons=max(job["max_persons"], len(dets)), unique_tracked=gate.unique_count,
                           progress=round(idx / total, 3) if total else 0.0)
            job.update(state="done", progress=1.0, output=str(out) if writer is not None and writer.isOpened() else None)
        except Exception as e:
            job.update(state="error", error=f"{e.__class__.__name__}: {e}")
        finally:
            cap.release()
            if writer is not None:
                writer.release()
