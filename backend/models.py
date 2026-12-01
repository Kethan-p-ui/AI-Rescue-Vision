"""Pydantic request schemas (input validation)."""
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

from .utils import validate_e164


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class UserIn(LoginIn):
    role: Literal["admin", "viewer"] = "viewer"


class StartIn(BaseModel):
    source: Literal["webcam", "stream"] = "webcam"
    camera_index: Optional[int] = Field(None, ge=0, le=20)
    stream_url: Optional[str] = Field(None, max_length=500)


class LocationIn(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracy: Optional[float] = Field(None, ge=0)
    altitude: Optional[float] = None
    heading: Optional[float] = None
    source: Literal["browser", "mobile", "external_gps"] = "browser"


class ClientGpsState(BaseModel):
    state: Literal["granted", "denied", "unavailable"]


class TelemetryIn(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    altitude_agl_m: Optional[float] = Field(None, gt=0)
    altitude_amsl_m: Optional[float] = None
    yaw_deg: Optional[float] = Field(None, ge=-360, le=360)
    pitch_down_deg: Optional[float] = Field(None, ge=-90, le=90)
    hfov_deg: Optional[float] = Field(None, gt=0, lt=180)


class OperatorIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    phone: str
    whatsapp_enabled: bool = True
    sms_enabled: bool = True
    opt_in: bool = False
    active: bool = True

    @field_validator("phone")
    @classmethod
    def _phone(cls, v):
        v = v.strip().replace(" ", "")
        if not validate_e164(v):
            raise ValueError("Phone must be in international E.164 format, e.g. +917416021172")
        return v


class OperatorUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=80)
    phone: Optional[str] = None
    whatsapp_enabled: Optional[bool] = None
    sms_enabled: Optional[bool] = None
    opt_in: Optional[bool] = None
    active: Optional[bool] = None

    @field_validator("phone")
    @classmethod
    def _phone(cls, v):
        if v is None:
            return v
        v = v.strip().replace(" ", "")
        if not validate_e164(v):
            raise ValueError("Phone must be in international E.164 format, e.g. +917416021172")
        return v


class TestAlertIn(BaseModel):
    confirm: bool = False


class StatusIn(BaseModel):
    status: Literal["unverified", "in_progress", "rescued", "false_alarm"]
    note: Optional[str] = Field(None, max_length=500)


class SettingsUpdate(BaseModel):
    mode: Optional[Literal["demo", "live"]] = None
    live_alerts_enabled: Optional[bool] = None
    auto_alert: Optional[bool] = None
    whatsapp_enabled: Optional[bool] = None
    sms_enabled: Optional[bool] = None
    confidence_threshold: Optional[float] = Field(None, ge=0.05, le=0.99)
    alert_cooldown_seconds: Optional[int] = Field(None, ge=0, le=86400)
    realert_seconds: Optional[int] = Field(None, ge=0, le=86400)
    min_consecutive_frames: Optional[int] = Field(None, ge=1, le=60)
    imgsz: Optional[int] = Field(None, ge=160, le=1920)
    tiled_inference: Optional[bool] = None
    camera_index: Optional[int] = Field(None, ge=0, le=20)
    stream_url: Optional[str] = Field(None, max_length=500)
    save_original: Optional[bool] = None
    save_crop: Optional[bool] = None
    retention_days: Optional[int] = Field(None, ge=0, le=3650)
    manual_latitude: Optional[float] = Field(None, ge=-90, le=90)
    manual_longitude: Optional[float] = Field(None, ge=-180, le=180)
    use_simulated_gps: Optional[bool] = None
    simulated_base_latitude: Optional[float] = Field(None, ge=-90, le=90)
    simulated_base_longitude: Optional[float] = Field(None, ge=-180, le=180)
    camera_hfov_deg: Optional[float] = Field(None, gt=0, lt=180)
    ground_elevation_m: Optional[float] = None
    reverse_geocoding: Optional[bool] = None
