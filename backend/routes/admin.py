import sqlite3
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request

from ..alert_service import validate_twilio_signature
from ..camera import validate_stream_url
from ..deps import admin_only, current_user, get_state
from ..models import OperatorIn, OperatorUpdate, SettingsUpdate, TestAlertIn
from ..utils import mask_phone, now_iso

router = APIRouter(prefix="/api", tags=["admin"])


def _op_out(op, full: bool):
    out = {**op, "phone_masked": mask_phone(op["phone"])}
    if not full:
        out.pop("phone")
    else:
        out["phone"] = op["phone"]
    return out


# ------------------------------------------------------------------ operators (admin only)
@router.get("/operators")
def list_operators(state=Depends(get_state), user=Depends(current_user)):
    return [_op_out(o, user["role"] == "admin") for o in state.db.query("SELECT * FROM operators ORDER BY id")]


@router.post("/operators", status_code=201)
def add_operator(body: OperatorIn, state=Depends(get_state), _=Depends(admin_only)):
    try:
        oid = state.db.execute("INSERT INTO operators(name,phone,whatsapp_enabled,sms_enabled,opt_in,active,created_at) VALUES(?,?,?,?,?,?,?)",
                               (body.name, body.phone, int(body.whatsapp_enabled), int(body.sms_enabled), int(body.opt_in), int(body.active), now_iso()))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "This phone number is already registered")
    return _op_out(state.db.one("SELECT * FROM operators WHERE id=?", (oid,)), True)


@router.put("/operators/{oid}")
def update_operator(oid: int, body: OperatorUpdate, state=Depends(get_state), _=Depends(admin_only)):
    if not state.db.one("SELECT id FROM operators WHERE id=?", (oid,)):
        raise HTTPException(404, "Operator not found")
    fields = {k: (int(v) if isinstance(v, bool) else v) for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    if fields:
        try:
            state.db.execute(f"UPDATE operators SET {','.join(k + '=?' for k in fields)} WHERE id=?", (*fields.values(), oid))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "This phone number is already registered")
    return _op_out(state.db.one("SELECT * FROM operators WHERE id=?", (oid,)), True)


@router.delete("/operators/{oid}")
def delete_operator(oid: int, state=Depends(get_state), _=Depends(admin_only)):
    if not state.db.one("SELECT id FROM operators WHERE id=?", (oid,)):
        raise HTTPException(404, "Operator not found")
    state.db.execute("DELETE FROM operators WHERE id=?", (oid,))
    return {"deleted": oid}


@router.post("/operators/{oid}/test")
def test_alert(oid: int, body: TestAlertIn, state=Depends(get_state), _=Depends(admin_only)):
    if not body.confirm:
        raise HTTPException(400, "Explicit confirmation required: send {\"confirm\": true}")
    op = state.db.one("SELECT * FROM operators WHERE id=?", (oid,))
    if not op:
        raise HTTPException(404, "Operator not found")
    return {"results": state.alerts.send_test(op)}


# ------------------------------------------------------------------ settings
@router.get("/settings")
def get_settings(state=Depends(get_state), _=Depends(current_user)):
    s = state.db.all_settings()
    warnings = []
    if state.cfg.admin_password == "admin123":
        warnings.append("Default administrator password is in use - change ADMIN_PASSWORD in .env")
    return {"settings": s, "live": state.alerts.live_status(s), "warnings": warnings}


@router.put("/settings")
def update_settings(body: SettingsUpdate, state=Depends(get_state), _=Depends(admin_only)):
    values = body.model_dump(exclude_unset=True)
    if values.get("stream_url"):
        try:
            validate_stream_url(values["stream_url"])
        except ValueError as e:
            raise HTTPException(422, str(e))
    state.db.set_settings(values)
    s = state.db.all_settings()
    return {"settings": s, "live": state.alerts.live_status(s)}


# ------------------------------------------------------------------ notifications
@router.get("/notifications")
def notifications(status: Optional[str] = None, limit: int = 200, state=Depends(get_state), _=Depends(current_user)):
    where, p = ("WHERE n.status=?", [status]) if status else ("", [])
    return state.db.query(
        f"SELECT n.id,n.event_id,e.detection_id,n.channel,n.recipient_masked,n.status,n.provider,n.attempts,n.error,n.is_test,n.message,n.created_at,n.updated_at"
        f" FROM notification_logs n LEFT JOIN detection_events e ON e.id=n.event_id {where} ORDER BY n.id DESC LIMIT ?", (*p, min(limit, 500)))


@router.post("/notifications/{nid}/retry")
def retry(nid: int, state=Depends(get_state), _=Depends(admin_only)):
    if not state.alerts.retry_now(nid):
        raise HTTPException(409, "Only failed, retrying or skipped notifications can be retried")
    return state.db.one("SELECT id,status,error,attempts FROM notification_logs WHERE id=?", (nid,))


@router.post("/webhooks/twilio")
async def twilio_status(request: Request, state=Depends(get_state)):
    """Provider delivery receipts - the only place a message becomes 'delivered'."""
    form = dict((await request.form()).items())
    if state.cfg.twilio_token:
        url = f"{state.cfg.public_base_url}{request.url.path}"
        if not validate_twilio_signature(state.cfg.twilio_token, url, {k: str(v) for k, v in form.items()}, request.headers.get("x-twilio-signature", "")):
            raise HTTPException(403, "Invalid signature")
    sid = form.get("MessageSid")
    if sid:
        state.alerts.apply_provider_status(sid, str(form.get("MessageStatus", "")), form.get("ErrorMessage") or form.get("ErrorCode"))
    return {"ok": True}
