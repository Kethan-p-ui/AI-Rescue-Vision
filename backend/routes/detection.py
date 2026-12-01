import asyncio
import json
import uuid
from pathlib import Path

import cv2
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, StreamingResponse

from ..camera import list_cameras, validate_stream_url
from ..deps import current_user, get_state
from ..detector import ClassMappingError, ModelNotFoundError, annotate, inspect_model
from ..gps_service import TYPE_LABELS, exif_gps
from ..models import StartIn
from ..pipeline import IMAGE_EXT, MAX_IMAGE_MB, MAX_VIDEO_MB, VIDEO_EXT, normalize_telemetry, process_image

router = APIRouter(prefix="/api", tags=["detection"])


def _require_model(state):
    info = inspect_model(state.cfg.model_path) if state.detector_factory.__name__ == "Detector" else {"status": "ready"}
    if info["status"] != "ready":
        raise HTTPException(503, f"Model not ready: {info.get('message', info['status'])}")


async def _save_upload(file: UploadFile, allowed: set, max_mb: int, dest_dir: Path) -> Path:
    ext = Path(file.filename or "").suffix.lower()
    if ext not in allowed:
        raise HTTPException(415, f"Unsupported file type. Allowed: {', '.join(sorted(allowed))}")
    dest = dest_dir / f"{uuid.uuid4().hex[:12]}{ext}"  # never trust the client's file name
    size = 0
    with open(dest, "wb") as f:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > max_mb * 1024 * 1024:
                f.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(413, f"File too large (max {max_mb} MB)")
            f.write(chunk)
    return dest


# ------------------------------------------------------------------ live control
@router.post("/detection/start")
def start(body: StartIn, state=Depends(get_state), _=Depends(current_user)):
    _require_model(state)
    s = state.db.all_settings()
    try:
        if body.source == "webcam":
            kind, value = "webcam", body.camera_index if body.camera_index is not None else s["camera_index"]
        else:
            kind, value = "stream", validate_stream_url(body.stream_url or s["stream_url"])
        state.session.start(kind, value)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    return state.session.stats


@router.post("/detection/pause")
def pause(state=Depends(get_state), _=Depends(current_user)):
    state.session.pause()
    return state.session.stats


@router.post("/detection/resume")
def resume(state=Depends(get_state), _=Depends(current_user)):
    state.session.resume()
    return state.session.stats


@router.post("/detection/stop")
def stop(state=Depends(get_state), _=Depends(current_user)):
    state.session.stop()
    return state.session.stats


@router.post("/detection/capture")
def capture(state=Depends(get_state), _=Depends(current_user)):
    try:
        return {"detection_id": state.session.capture_now()}
    except LookupError as e:
        raise HTTPException(409, str(e))


@router.get("/detection/status")
def status(state=Depends(get_state), _=Depends(current_user)):
    s = state.db.all_settings()
    loc = state.locs.current(s)
    return {**state.session.stats, "mode": s["mode"], "confidence_threshold": s["confidence_threshold"],
            "gps": {"available": loc["location_type"] != "unavailable", "type": loc["location_type"], "label": TYPE_LABELS[loc["location_type"]],
                    "source": loc["source"], "client_state": state.locs.client_state}}


@router.get("/detection/stream")
async def stream(state=Depends(get_state), _=Depends(current_user)):
    async def gen():
        while state.session.running or state.session.latest_jpeg:
            jpeg = state.session.latest_jpeg
            if jpeg:
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
            await asyncio.sleep(0.04)
    return StreamingResponse(gen(), media_type="multipart/x-mixed-replace; boundary=frame")


@router.get("/cameras")
async def cameras(state=Depends(get_state), _=Depends(current_user)):
    if state.session.running:
        raise HTTPException(409, "Stop detection before scanning for cameras")
    return await run_in_threadpool(list_cameras)


# ------------------------------------------------------------------ uploads
@router.post("/detect/image")
async def detect_image(file: UploadFile = File(...), notify: bool = Form(False), state=Depends(get_state), _=Depends(current_user)):
    _require_model(state)
    path = await _save_upload(file, IMAGE_EXT, MAX_IMAGE_MB, state.cfg.storage_dir / "uploads")
    s = state.db.all_settings()
    try:
        det = state.image_detector()
        img, annotated, dets, ms = await run_in_threadpool(process_image, path, s, det, state.events, state.locs, notify)
    except ValueError as e:
        path.unlink(missing_ok=True)
        raise HTTPException(422, str(e))
    except (ModelNotFoundError, ClassMappingError) as e:
        raise HTTPException(503, str(e))
    rid = uuid.uuid4().hex[:12]
    res = state.cfg.storage_dir / "results"
    cv2.imwrite(str(res / f"{rid}.jpg"), annotated)
    cv2.imwrite(str(res / f"{rid}_original.jpg"), img)
    det_id = None
    if dets:
        loc = state.locs.for_upload(s, exif_gps(path))
        det_id = state.events.create(frame=img, annotated=annotated, dets=dets, location=loc, source_label=f"uploaded image",
                                     source_kind="image", mode=s["mode"], notify=notify, settings=s)
    return {"result_id": rid, "annotated_url": f"/api/results/{rid}.jpg", "original_url": f"/api/results/{rid}_original.jpg",
            "person_count": len(dets), "inference_ms": ms, "detection_id": det_id,
            "detections": [{"confidence_pct": round(d["conf"] * 100, 1), "bbox": [round(v) for v in d["bbox"]]} for d in dets]}


@router.post("/detect/video")
async def detect_video(file: UploadFile = File(...), telemetry: UploadFile = File(None), notify: bool = Form(False),
                       state=Depends(get_state), _=Depends(current_user)):
    _require_model(state)
    path = await _save_upload(file, VIDEO_EXT, MAX_VIDEO_MB, state.cfg.storage_dir / "uploads")
    cap = cv2.VideoCapture(str(path))
    ok = cap.isOpened() and cap.read()[0]
    cap.release()
    if not ok:
        path.unlink(missing_ok=True)
        raise HTTPException(422, "File is not a readable video")
    track = []
    if telemetry is not None:
        try:
            raw = json.loads((await telemetry.read(2_000_000)).decode())
            track = [normalize_telemetry(r) for r in raw]
        except Exception:
            raise HTTPException(422, "Telemetry must be a JSON list of {t, lat, lon, alt_agl, yaw, pitch, hfov}")
    try:
        jid = state.jobs.start(path, track, notify, label=Path(file.filename or "video").name[:60])
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    return {"job_id": jid}


@router.get("/jobs/{job_id}")
def job(job_id: str, state=Depends(get_state), _=Depends(current_user)):
    j = state.jobs.jobs.get(job_id)
    if not j:
        raise HTTPException(404, "Unknown job")
    return {k: v for k, v in j.items() if k != "output"} | {"download_url": f"/api/jobs/{job_id}/download" if j["output"] else None}


@router.get("/jobs/{job_id}/download")
def job_download(job_id: str, state=Depends(get_state), _=Depends(current_user)):
    j = state.jobs.jobs.get(job_id)
    if not j or not j["output"]:
        raise HTTPException(404, "No processed video")
    return FileResponse(j["output"], media_type="video/mp4", filename=f"processed_{job_id}.mp4")


@router.get("/results/{name}")
def result_image(name: str, download: bool = False, state=Depends(get_state), _=Depends(current_user)):
    import re
    if not re.fullmatch(r"[a-f0-9]{12}(_original)?\.jpg", name):
        raise HTTPException(404)
    p = state.cfg.storage_dir / "results" / name
    if not p.is_file():
        raise HTTPException(404)
    return FileResponse(p, media_type="image/jpeg", filename=name if download else None)
