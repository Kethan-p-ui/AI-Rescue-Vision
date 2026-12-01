"""Event gating: turns per-frame tracked detections into *one* confirmed event per person."""
from .utils import iou


class SimpleIoUTracker:
    """Fallback tracker (used in tiled mode where Ultralytics ByteTrack cannot be used)."""

    def __init__(self, iou_thr=0.3, max_age=15):
        self.iou_thr, self.max_age, self.next_id, self.tracks = iou_thr, max_age, 1, {}

    def update(self, dets):
        used, frame = set(), 0
        for t in self.tracks.values():
            t["age"] += 1
        for d in sorted(dets, key=lambda d: -d["conf"]):
            best, best_iou = None, self.iou_thr
            for tid, t in self.tracks.items():
                if tid in used:
                    continue
                v = iou(d["bbox"], t["bbox"])
                if v > best_iou:
                    best, best_iou = tid, v
            if best is None:
                best, self.next_id = self.next_id, self.next_id + 1
            self.tracks[best] = {"bbox": d["bbox"], "age": 0}
            used.add(best)
            d["track_id"] = best
        self.tracks = {k: v for k, v in self.tracks.items() if v["age"] <= self.max_age}
        return dets


class EventGate:
    """A tracked person becomes an alert-worthy event when seen in `min_frames` consecutive frames.

    - one event per confirmed track; the same track cannot fire again within `cooldown_s`
    - optional re-alert after `realert_s` (>= cooldown) while the track stays visible
    - a *new* track whose box overlaps a recently alerted one (IoU > dup_iou) inside the cooldown is
      treated as the same person (tracker ID switch) and does not create a new event
    Track IDs are short-lived tracker labels, not identities. No face recognition is used."""

    def __init__(self, min_frames=3, cooldown_s=60, realert_s=0, dup_iou=0.4):
        self.configure(min_frames, cooldown_s, realert_s)
        self.dup_iou, self.streak, self.alerted, self.confirmed_ids = dup_iou, {}, {}, set()

    def configure(self, min_frames, cooldown_s, realert_s):
        self.min_frames = max(1, int(min_frames))
        self.cooldown_s = max(0, float(cooldown_s))
        self.realert_s = max(self.cooldown_s, float(realert_s)) if realert_s else 0

    @property
    def unique_count(self):
        return len(self.confirmed_ids)

    def update(self, dets, now):
        """dets: dicts with track_id/bbox/conf (already above the confidence threshold). Returns newly confirmed."""
        seen = {d["track_id"] for d in dets if d.get("track_id") is not None}
        self.streak = {k: v for k, v in self.streak.items() if k in seen}
        for tid, rec in list(self.alerted.items()):
            if now - rec["time"] > max(600, self.cooldown_s * 10) and tid not in seen:
                del self.alerted[tid]
        new = []
        for d in dets:
            tid = d.get("track_id")
            if tid is None:
                continue
            self.streak[tid] = self.streak.get(tid, 0) + 1
            if tid in self.alerted:
                self.alerted[tid]["bbox"] = d["bbox"]
                if self.realert_s and now - self.alerted[tid]["time"] >= self.realert_s:
                    self.alerted[tid]["time"] = now
                    new.append(d)
                continue
            if self.streak[tid] < self.min_frames:
                continue
            dup = any(iou(d["bbox"], r["bbox"]) > self.dup_iou and now - r["time"] < self.cooldown_s
                      for r in self.alerted.values())
            self.alerted[tid] = {"time": now, "bbox": d["bbox"]}
            if dup:
                continue
            self.confirmed_ids.add(tid)
            new.append(d)
        return new
