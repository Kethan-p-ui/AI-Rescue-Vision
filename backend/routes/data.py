import csv
import io
import json
import time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, StreamingResponse

from ..deps import admin_only, current_user, get_state
from ..gps_service import TYPE_LABELS
from ..grok_service import GrokError, analyze_image
from ..models import StatusIn
from ..security import verify_media
from ..utils import directions_link, now_iso

router = APIRouter(prefix="/api", tags=["data"])
IMG_KINDS = {"annotated": "image_path", "original": "original_path", "crop": "crop_path"}


def serialize(db, ev: dict, detail=False) -> dict:
    ops = db.query("SELECT DISTINCT recipient_masked FROM notification_logs WHERE event_id=? AND is_test=0", (ev["id"],))
    out = {**ev, "bbox": json.loads(ev["bbox_json"]) if ev.get("bbox_json") else None,
           "image_url": f"/api/detections/{ev['detection_id']}/image" if ev.get("image_path") else None,
           "location_label": TYPE_LABELS.get(ev["location_type"], ev["location_type"]),
           "directions_link": directions_link(ev["latitude"], ev["longitude"]),
           "operators_masked": [o["recipient_masked"] for o in ops]}
    for k in ("bbox_json", "image_path", "original_path", "crop_path"):
        out.pop(k, None)
    if detail:
        out["persons"] = db.query("SELECT track_id,confidence_pct,x1,y1,x2,y2 FROM detected_persons WHERE event_id=?", (ev["id"],))
        out["images"] = [k for k, col in IMG_KINDS.items() if db.one(f"SELECT {col} c FROM detection_events WHERE id=?", (ev["id"],))["c"]]
        out["notifications"] = db.query("SELECT id,channel,recipient_masked,status,attempts,error,updated_at FROM notification_logs WHERE event_id=?", (ev["id"],))
        out["verification_history"] = db.query("SELECT status,changed_by,note,changed_at FROM rescue_verification WHERE event_id=? ORDER BY id", (ev["id"],))
    return out


def _filters(q, alert_status, verification, has_location, min_conf, date_from, date_to):
    where, p = ["1=1"], []
    if q:
        where.append("(detection_id LIKE ? OR camera_source LIKE ? OR location_name LIKE ?)")
        p += [f"%{q}%"] * 3
    if alert_status:
        where.append("alert_status=?"); p.append(alert_status)
    if verification:
        where.append("verification_status=?"); p.append(verification)
    if has_location is not None:
        where.append("latitude IS NOT NULL" if has_location else "latitude IS NULL")
    if min_conf is not None:
        where.append("confidence_pct>=?"); p.append(min_conf)
    if date_from:
        where.append("detected_at>=?"); p.append(date_from)
    if date_to:
        where.append("detected_at<=?"); p.append(date_to + "T23:59:59")
    return " AND ".join(where), p


@router.get("/detections")
def list_detections(q: Optional[str] = None, alert_status: Optional[str] = None, verification: Optional[str] = None,
                    has_location: Optional[bool] = None, min_conf: Optional[float] = None, date_from: Optional[str] = None,
                    date_to: Optional[str] = None, limit: int = Query(100, le=500), offset: int = 0,
                    state=Depends(get_state), _=Depends(current_user)):
    w, p = _filters(q, alert_status, verification, has_location, min_conf, date_from, date_to)
    rows = state.db.query(f"SELECT * FROM detection_events WHERE {w} ORDER BY id DESC LIMIT ? OFFSET ?", (*p, limit, offset))
    total = state.db.one(f"SELECT COUNT(*) n FROM detection_events WHERE {w}", p)["n"]
    return {"total": total, "items": [serialize(state.db, r) for r in rows]}


@router.get("/detections/export/csv")
def export_csv(q: Optional[str] = None, alert_status: Optional[str] = None, verification: Optional[str] = None,
               has_location: Optional[bool] = None, min_conf: Optional[float] = None, date_from: Optional[str] = None,
               date_to: Optional[str] = None, state=Depends(get_state), _=Depends(current_user)):
    w, p = _filters(q, alert_status, verification, has_location, min_conf, date_from, date_to)
    rows = [serialize(state.db, r) for r in state.db.query(f"SELECT * FROM detection_events WHERE {w} ORDER BY id DESC", p)]
    cols = ["detection_id", "detected_at", "person_count", "confidence_pct", "latitude", "longitude", "location_accuracy",
            "location_label", "location_source", "location_name", "maps_link", "camera_source", "mode", "alert_status", "verification_status"]
    buf = io.StringIO()
    wr = csv.writer(buf)
    wr.writerow(cols + ["operators_masked"])
    for r in rows:
        wr.writerow([r.get(c) for c in cols] + [";".join(r["operators_masked"])])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=detections.csv"})


@router.get("/detections/{det_id}")
def detail(det_id: str, state=Depends(get_state), _=Depends(current_user)):
    ev = state.db.get_event(detection_id=det_id)
    if not ev:
        raise HTTPException(404, "Detection not found")
    return serialize(state.db, ev, detail=True)


@router.get("/detections/{det_id}/image")
def image(det_id: str, kind: str = "annotated", download: bool = False, state=Depends(get_state), _=Depends(current_user)):
    ev = state.db.get_event(detection_id=det_id)
    col = IMG_KINDS.get(kind)
    if not ev or not col or not ev.get(col):
        raise HTTPException(404, "Image not found")
    p = state.cfg.storage_dir / ev[col]
    if not p.is_file():
        raise HTTPException(404, "Image file missing (possibly removed by retention policy)")
    return FileResponse(p, media_type="image/jpeg", filename=f"{det_id}_{kind}.jpg" if download else None)


@router.get("/media/{det_id}/{kind}")
def signed_media(det_id: str, kind: str, exp: int, sig: str, state=Depends(get_state)):
    """Time-limited, HMAC-signed URL so the messaging provider can fetch the alert image without a login."""
    if kind not in IMG_KINDS or not verify_media(state.cfg.secret_key, det_id, kind, exp, sig):
        raise HTTPException(403, "Invalid or expired link")
    ev = state.db.get_event(detection_id=det_id)
    if not ev or not ev.get(IMG_KINDS[kind]):
        raise HTTPException(404)
    return FileResponse(state.cfg.storage_dir / ev[IMG_KINDS[kind]], media_type="image/jpeg")


@router.put("/detections/{det_id}/status")
def set_status(det_id: str, body: StatusIn, state=Depends(get_state), user=Depends(current_user)):
    ev = state.db.get_event(detection_id=det_id)
    if not ev:
        raise HTTPException(404, "Detection not found")
    state.db.update_event(ev["id"], verification_status=body.status)
    state.db.execute("INSERT INTO rescue_verification(event_id,status,changed_by,note,changed_at) VALUES(?,?,?,?,?)",
                     (ev["id"], body.status, user["username"], body.note, now_iso()))
    state.bus.publish({"type": "status", "detection_id": det_id, "status": body.status})
    return {"detection_id": det_id, "status": body.status}


@router.post("/detections/{det_id}/analyze")
async def analyze_detection(det_id: str, force: bool = False, state=Depends(get_state), _=Depends(current_user)):
    ev = state.db.get_event(detection_id=det_id)
    if not ev:
        raise HTTPException(404, "Detection not found")
    if ev.get("ai_summary") and not force:
        return {"detection_id": det_id, "ai_summary": ev["ai_summary"], "ai_analyzed_at": ev["ai_analyzed_at"],
                "model": state.cfg.xai_model, "cached": True}
    rel = ev.get("original_path") or ev.get("image_path")
    if not rel:
        raise HTTPException(404, "No captured image available for this detection")
    ctx = f"{ev['person_count']} person(s), confidence {ev['confidence_pct']:.1f}%, source {ev.get('camera_source') or 'unknown'}"
    try:
        summary = await run_in_threadpool(analyze_image, state.cfg.storage_dir / rel, state.cfg.xai_api_key, state.cfg.xai_model, ctx)
    except GrokError as e:
        raise HTTPException(e.status_code, str(e))
    ts = now_iso()
    state.db.update_event(ev["id"], ai_summary=summary, ai_analyzed_at=ts)
    return {"detection_id": det_id, "ai_summary": summary, "ai_analyzed_at": ts, "model": state.cfg.xai_model, "cached": False}


@router.delete("/detections/{det_id}")
def delete(det_id: str, state=Depends(get_state), _=Depends(admin_only)):
    import shutil
    ev = state.db.get_event(detection_id=det_id)
    if not ev:
        raise HTTPException(404)
    shutil.rmtree(state.cfg.storage_dir / "detections" / det_id, ignore_errors=True)
    state.db.execute("DELETE FROM detection_events WHERE id=?", (ev["id"],))
    return {"deleted": det_id}


@router.get("/map/markers")
def markers(include_false_alarms: bool = False, state=Depends(get_state), _=Depends(current_user)):
    """Only detections with valid coordinates produce markers."""
    where = "latitude IS NOT NULL AND longitude IS NOT NULL" + ("" if include_false_alarms else " AND verification_status!='false_alarm'")
    return [serialize(state.db, r) for r in state.db.query(f"SELECT * FROM detection_events WHERE {where} ORDER BY id DESC LIMIT 500")]


@router.get("/stats")
def stats(state=Depends(get_state), _=Depends(current_user)):
    db = state.db
    n = lambda sql, p=(): db.one(sql, p)["n"]
    latest = db.one("SELECT * FROM detection_events ORDER BY id DESC LIMIT 1")
    latest_loc = db.one("SELECT * FROM detection_events WHERE latitude IS NOT NULL ORDER BY id DESC LIMIT 1")
    return {
        "events_total": n("SELECT COUNT(*) n FROM detection_events"),
        "alerts_delivered": n("SELECT COUNT(*) n FROM notification_logs WHERE status='delivered' AND is_test=0"),
        "alerts_accepted": n("SELECT COUNT(*) n FROM notification_logs WHERE status='queued' AND is_test=0"),
        "alerts_simulated": n("SELECT COUNT(*) n FROM notification_logs WHERE status='simulated' AND is_test=0"),
        "alerts_pending": n("SELECT COUNT(*) n FROM notification_logs WHERE status IN ('pending','retrying') AND is_test=0"),
        "alerts_failed": n("SELECT COUNT(*) n FROM notification_logs WHERE status='failed' AND is_test=0"),
        "latest": serialize(db, latest) if latest else None,
        "latest_with_location": serialize(db, latest_loc) if latest_loc else None,
    }
