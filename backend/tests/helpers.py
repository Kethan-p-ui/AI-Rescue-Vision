"""Fakes so the real pipeline can be tested without a camera, GPU or messaging account."""
import time

import numpy as np

from backend.settings import Config
from backend.state import AppState


class FakeDetector:
    script = staticmethod(lambda i: [])  # frame index -> list of detections

    def __init__(self, path=None):
        self.i, self.device = 0, "cpu"

    def detect(self, frame, conf, imgsz=640, track=False, tiled=False):
        dets = FakeDetector.script(self.i)
        self.i += 1
        return [dict(d) for d in dets if d["conf"] >= conf]  # emulate the model's confidence threshold


class FakeSource:
    def __init__(self, kind=None, value=None, frames=60):
        self.status, self.label, self.n, self.frames = "connected", "Fake camera", 0, frames

    def start(self):
        return self

    def read(self, timeout=1.0):
        if self.n >= self.frames:
            time.sleep(0.05)
            return None
        self.n += 1
        time.sleep(0.002)
        return np.full((480, 640, 3), 90, np.uint8)

    def stop(self):
        self.status = "stopped"


class MockProvider:
    name = "mock"

    def __init__(self, outcomes=()):
        self.outcomes, self.calls = list(outcomes), []

    def send(self, channel, to, body, media_url=None, **kw):
        self.calls.append({"channel": channel, "to": to, "body": body, "media_url": media_url})
        o = self.outcomes.pop(0) if self.outcomes else "ok"
        if isinstance(o, Exception):
            raise o
        return {"sid": f"SM{len(self.calls)}", "status": "queued"}


def make_state(tmp_path, provider=None, **cfg_over):
    cfg = Config(storage_dir=tmp_path / "storage", database_path=tmp_path / "t.db", model_path=tmp_path / "missing.pt",
                 secret_key="test-secret", public_base_url="https://example.test", admin_password="s3cret!", **cfg_over)
    st = AppState(cfg, detector_factory=FakeDetector, source_factory=lambda k, v: FakeSource(k, v), live_provider=provider or MockProvider())
    return st


def go_live(st, opt_in=True):
    st.cfg.twilio_sid, st.cfg.twilio_token = "ACtest", "tok"
    st.cfg.twilio_whatsapp_from, st.cfg.twilio_sms_from = "whatsapp:+14155238886", "+15005550006"
    st.db.set_settings({"mode": "live", "live_alerts_enabled": True})
    if opt_in:
        st.db.execute("UPDATE operators SET opt_in=1")


def wait_for(fn, timeout=6.0):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.05)
    return fn()


PERSON = {"bbox": [100, 100, 220, 360], "conf": 0.948, "track_id": 1}
