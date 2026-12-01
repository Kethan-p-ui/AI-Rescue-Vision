"""Static configuration (from .env) and the default values of runtime settings."""
import os
import secrets
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:  # python-dotenv is optional at import time
    pass

ROOT = Path(__file__).resolve().parent.parent


def _path(value: str) -> Path:
    p = Path(value)
    return p if p.is_absolute() else ROOT / p


def _bool(value, default=False) -> bool:
    if value is None or value == "":
        return default
    return str(value).strip().lower() in ("1", "true", "yes", "on")


class Config:
    """Process-level configuration. Secrets live here, never in the frontend."""

    def __init__(self, **overrides):
        env = os.environ.get
        self.root = ROOT
        self.model_path = _path(env("MODEL_PATH", "models/yolov8n.pt"))
        db_url = env("DATABASE_URL", "sqlite:///./rescue.db")
        self.database_path = _path(db_url[len("sqlite:///"):] if db_url.startswith("sqlite:///") else db_url)
        self.storage_dir = _path(env("STORAGE_DIR", "storage"))
        self.admin_username = env("ADMIN_USERNAME", "admin")
        self.admin_password = env("ADMIN_PASSWORD", "admin123")
        self.operator_phone = env("OPERATOR_PHONE", "+917416021172")
        self.twilio_sid = env("TWILIO_ACCOUNT_SID", "")
        self.twilio_token = env("TWILIO_AUTH_TOKEN", "")
        self.twilio_whatsapp_from = env("TWILIO_WHATSAPP_FROM", "")
        self.twilio_sms_from = env("TWILIO_SMS_FROM", "")
        self.twilio_whatsapp_content_sid = env("TWILIO_WHATSAPP_CONTENT_SID", "")
        self.public_base_url = env("PUBLIC_MEDIA_BASE_URL", "").rstrip("/")
        self.gps_serial_port = env("GPS_SERIAL_PORT", "")
        self.gps_serial_baud = int(env("GPS_SERIAL_BAUD", "9600"))
        self.xai_api_key = env("XAI_API_KEY", "")
        self.xai_model = env("XAI_MODEL", "grok-2-vision-1212")
        self.cors_origins = [o.strip() for o in env("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]
        self.cors_origin_regex = env("CORS_ORIGIN_REGEX", r"https://.*\.vercel\.app")
        self.env_defaults = {
            "mode": "demo" if _bool(env("DEMO_MODE"), True) else "live",
            "live_alerts_enabled": _bool(env("LIVE_ALERTS_ENABLED"), False),
            "confidence_threshold": float(env("CONFIDENCE_THRESHOLD", "0.60")),
            "alert_cooldown_seconds": int(env("ALERT_COOLDOWN_SECONDS", "60")),
            "camera_index": int(env("CAMERA_INDEX", "0")),
        }
        for k, v in overrides.items():
            setattr(self, k, v)
        self.default_admin_password = self.admin_password == "admin123"
        self.storage_dir = Path(self.storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        for sub in ("detections", "videos", "uploads", "results"):
            (self.storage_dir / sub).mkdir(exist_ok=True)
        self.secret_key = getattr(self, "secret_key", None) or env("SECRET_KEY") or self._persisted_secret()

    def _persisted_secret(self) -> str:
        f = self.storage_dir / ".secret_key"
        if f.exists():
            return f.read_text().strip()
        key = secrets.token_hex(32)
        f.write_text(key)
        return key

    def twilio_configured(self, channel: str) -> bool:
        base = self.twilio_sid and self.twilio_token
        return bool(base and (self.twilio_whatsapp_from if channel == "whatsapp" else self.twilio_sms_from))

    def default_settings(self) -> dict:
        e = self.env_defaults
        return {
            "mode": e["mode"],                        # demo | live
            "live_alerts_enabled": e["live_alerts_enabled"],
            "auto_alert": True,
            "whatsapp_enabled": True,
            "sms_enabled": True,
            "confidence_threshold": e["confidence_threshold"],
            "alert_cooldown_seconds": e["alert_cooldown_seconds"],
            "realert_seconds": 0,                     # 0 = never re-alert the same tracked person
            "min_consecutive_frames": 3,
            "imgsz": 640,
            "tiled_inference": False,
            "camera_index": e["camera_index"],
            "stream_url": "",
            "save_original": True,
            "save_crop": True,
            "retention_days": 30,
            "manual_latitude": None,                  # manually configured search-area / camera position
            "manual_longitude": None,
            "use_simulated_gps": True,                # demo mode only
            "simulated_base_latitude": 17.3850,       # Hyderabad, clearly labelled SIMULATED
            "simulated_base_longitude": 78.4867,
            "gps_max_age_seconds": 60,
            "camera_hfov_deg": None,                  # needed only for drone target estimation
            "ground_elevation_m": 0.0,
            "reverse_geocoding": True,
            "geocoder_user_agent": "AI-Rescue-Vision/1.0 (academic project)",
        }
