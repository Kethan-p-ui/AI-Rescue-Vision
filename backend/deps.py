from typing import Optional

from fastapi import Depends, HTTPException, Query, Request

from .security import verify_token


def get_state(request: Request):
    return request.app.state.rescue


def current_user(request: Request, token: Optional[str] = Query(None), state=Depends(get_state)):
    """Bearer header, or ?token= (needed for <img>/<video>/MJPEG tags that cannot send headers)."""
    auth = request.headers.get("authorization", "")
    raw = auth[7:] if auth.lower().startswith("bearer ") else token
    data = verify_token(state.cfg.secret_key, raw) if raw else None
    if not data:
        raise HTTPException(401, "Authentication required")
    return {"username": data["u"], "role": data["r"]}


def admin_only(user=Depends(current_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "Administrator privileges required")
    return user
