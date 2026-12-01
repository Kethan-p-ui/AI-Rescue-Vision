from fastapi import APIRouter, Depends, HTTPException

from ..deps import admin_only, current_user, get_state
from ..models import LoginIn, UserIn
from ..security import hash_password, make_token, verify_password
from ..utils import now_iso

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
def login(body: LoginIn, state=Depends(get_state)):
    u = state.db.one("SELECT * FROM users WHERE username=?", (body.username,))
    if not u or not verify_password(body.password, u["password_hash"]):
        raise HTTPException(401, "Invalid username or password")
    return {"token": make_token(state.cfg.secret_key, u["username"], u["role"]), "username": u["username"], "role": u["role"]}


@router.get("/me")
def me(user=Depends(current_user)):
    return user


@router.post("/users", status_code=201)
def create_user(body: UserIn, state=Depends(get_state), _=Depends(admin_only)):
    if state.db.one("SELECT id FROM users WHERE username=?", (body.username,)):
        raise HTTPException(409, "Username already exists")
    state.db.execute("INSERT INTO users(username,password_hash,role,created_at) VALUES(?,?,?,?)",
                     (body.username, hash_password(body.password), body.role, now_iso()))
    return {"username": body.username, "role": body.role}
