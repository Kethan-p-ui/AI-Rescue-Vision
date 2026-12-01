"""Password hashing, signed tokens and signed media URLs (stdlib only)."""
import base64
import hashlib
import hmac
import json
import os
import time


def hash_password(password: str, salt: bytes = None) -> str:
    salt = salt or os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)
    return f"{salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, _ = stored.split("$")
        return hmac.compare_digest(hash_password(password, bytes.fromhex(salt_hex)), stored)
    except ValueError:
        return False


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def make_token(secret: str, username: str, role: str, ttl: int = 8 * 3600) -> str:
    payload = _b64(json.dumps({"u": username, "r": role, "exp": int(time.time()) + ttl}).encode())
    sig = _b64(hmac.new(secret.encode(), payload.encode(), hashlib.sha256).digest())
    return f"{payload}.{sig}"


def verify_token(secret: str, token: str):
    """Return {'u','r','exp'} or None."""
    try:
        payload, sig = token.split(".")
        good = _b64(hmac.new(secret.encode(), payload.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, good):
            return None
        data = json.loads(_unb64(payload))
        return data if data["exp"] > time.time() else None
    except Exception:
        return None


def sign_media(secret: str, detection_id: str, kind: str, exp: int) -> str:
    msg = f"{detection_id}:{kind}:{exp}".encode()
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()


def verify_media(secret: str, detection_id: str, kind: str, exp: int, sig: str) -> bool:
    return exp > time.time() and hmac.compare_digest(sign_media(secret, detection_id, kind, exp), sig or "")
