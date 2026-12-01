"""Core behaviour tests (no network, no real messaging). Run: pytest backend/tests"""
import json
import time

import cv2
import numpy as np

from backend.alert_service import ProviderError, map_provider_status, validate_twilio_signature
from backend.camera import VideoSource, validate_stream_url
from backend.database import Database
from backend.detector import ClassMappingError, Detector, ModelNotFoundError, find_person_class, inspect_model
from backend.gps_service import LocationService, exif_gps, parse_gga, project_to_ground, telemetry_at
from backend.pipeline import process_image
from backend.security import make_token, sign_media, verify_media, verify_token
from backend.tracker import EventGate
from backend.utils import mask_phone, maps_link, validate_e164

from .helpers import PERSON, FakeDetector, FakeSource, MockProvider, go_live, make_state, wait_for


def run_session(st, script, frames=60, settings=None):
    FakeDetector.script = staticmethod(script)
    st.db.set_settings({"min_consecutive_frames": 3, **(settings or {})})
    st.alerts.start()
    st.session.source_factory = lambda k, v: FakeSource(k, v, frames)
    st.session.start("webcam", 0)
    wait_for(lambda: st.session.stats["frames"] >= frames)
    st.session.stop()
    wait_for(lambda: all(r["status"] != "pending" for r in st.db.query("SELECT status FROM notification_logs")))


# ---------- 1-3 detection scenarios
def test_no_person(tmp_path):
    st = make_state(tmp_path)
    run_session(st, lambda i: [])
    assert st.db.query("SELECT * FROM detection_events") == []


def test_one_person_creates_single_event_with_images(tmp_path):
    st = make_state(tmp_path)
    run_session(st, lambda i: [PERSON])
    evs = st.db.query("SELECT * FROM detection_events")
    assert len(evs) == 1                                  # 60 frames of the same person -> ONE event (duplicate prevention)
    e = evs[0]
    assert e["detection_id"] == "SAR-0001" and e["person_count"] == 1 and e["confidence_pct"] == 94.8
    for k in ("image_path", "original_path", "crop_path"):  # 6: automatic capture
        assert (st.cfg.storage_dir / e[k]).is_file()
    assert len(st.db.query("SELECT * FROM detected_persons")) == 1


def test_multiple_persons(tmp_path):
    st = make_state(tmp_path)
    two = [PERSON, {"bbox": [400, 120, 500, 380], "conf": 0.81, "track_id": 2}]
    run_session(st, lambda i: two)
    e = st.db.query("SELECT * FROM detection_events")[0]
    assert e["person_count"] == 2 and len(st.db.query("SELECT * FROM detected_persons")) == 2


def test_low_confidence_ignored(tmp_path):
    st = make_state(tmp_path)  # threshold 0.60
    run_session(st, lambda i: [{**PERSON, "conf": 0.45}])
    assert st.db.query("SELECT * FROM detection_events") == []


# ---------- 9 duplicate prevention
def test_gate_cooldown_and_id_switch():
    g = EventGate(min_frames=3, cooldown_s=60)
    fired = 0
    for i in range(100):
        fired += len(g.update([{"track_id": 1, "bbox": [10, 10, 50, 120], "conf": .9}], i * 0.04))
    assert fired == 1
    # tracker re-labels the same person (new id, same place) inside the cooldown -> still no new event
    for i in range(10):
        fired += len(g.update([{"track_id": 7, "bbox": [12, 11, 52, 121], "conf": .9}], 5 + i * 0.04))
    assert fired == 1
    # a genuinely different person elsewhere -> new event
    for i in range(5):
        fired += len(g.update([{"track_id": 8, "bbox": [400, 300, 450, 420], "conf": .9}], 6 + i * 0.04))
    assert fired == 2 and g.unique_count == 2


def test_gate_needs_consecutive_frames():
    g = EventGate(min_frames=3, cooldown_s=60)
    d = {"track_id": 1, "bbox": [0, 0, 10, 10], "conf": .9}
    assert g.update([d], 0) == [] and g.update([], 0.1) == [] and g.update([d], 0.2) == [] and g.update([d], 0.3) == []
    assert len(g.update([d], 0.4)) == 1


# ---------- 7/8 GPS
def test_gps_sources_and_labels(tmp_path):
    ls, live, demo = LocationService(), {"mode": "live", "gps_max_age_seconds": 60}, {"mode": "demo", "use_simulated_gps": True,
        "simulated_base_latitude": 17.38, "simulated_base_longitude": 78.48, "gps_max_age_seconds": 60}
    assert ls.resolve(live)["location_type"] == "unavailable"          # live mode never invents coordinates
    ls.set_client_state("denied")                                       # 8: permission denied
    assert "denied" in ls.resolve(live)["note"].lower()
    assert ls.resolve(demo)["location_type"] == "simulated"
    ls.update_device(17.4, 78.5, 12.0, "browser")                       # 7: valid GPS
    r = ls.resolve(live)
    assert r["location_type"] == "camera_location" and r["source"] == "browser" and r["accuracy"] == 12.0
    ls2 = LocationService()
    r = ls2.resolve({**live, "manual_latitude": 17.1, "manual_longitude": 78.1})
    assert r["source"] == "manual"
    ls2.update_telemetry({"latitude": 17.2, "longitude": 78.2})
    assert ls2.resolve(live)["location_type"] == "drone_location"
    ls2.update_telemetry({"latitude": 17.2, "longitude": 78.2, "altitude_agl_m": 40, "yaw_deg": 90, "pitch_down_deg": 60, "hfov_deg": 84})
    r = ls2.resolve(live, bbox=[300, 200, 340, 300], frame_size=(640, 480))
    assert r["location_type"] == "estimated_person" and r["longitude"] > 78.2  # facing east -> target is east of the drone


def test_simulated_never_in_live_mode():
    assert LocationService.simulated({"mode": "live", "use_simulated_gps": True}) is None


def test_projection_math_and_rejection():
    assert project_to_ground(17, 78, 50, 0, 90, 80, 320, 240, 640, 480) == (17, 78)
    assert project_to_ground(17, 78, 50, 0, 10, 80, 320, 0, 640, 480) is None   # ray points above the horizon
    assert project_to_ground(17, 78, None, 0, 45, 80, 1, 1, 640, 480) is None


def test_nmea_and_telemetry_sync():
    fix = parse_gga("$GPGGA,123519,1723.100,N,07829.200,E,1,08,0.9,545.4,M,46.9,M,,*47")
    assert abs(fix["latitude"] - 17.385) < 1e-4 and parse_gga("$GPGGA,123519,,,,,0,00,,,M,,M,,*66") is None
    track = [{"t": 0}, {"t": 5}]
    assert telemetry_at(track, 4.6)["t"] == 5 and telemetry_at(track, 20) is None


def test_exif_absent_returns_none(tmp_path):
    p = tmp_path / "a.jpg"
    cv2.imwrite(str(p), np.zeros((20, 20, 3), np.uint8))
    assert exif_gps(p) is None


def test_exif_gps_read(tmp_path):
    from PIL import Image
    im = Image.new("RGB", (20, 20))
    ex = im.getexif()
    ex.get_ifd(0x8825).update({1: "N", 2: (17.0, 23.0, 6.0), 3: "E", 4: (78.0, 29.0, 12.0)})
    p = tmp_path / "g.jpg"
    im.save(p, exif=ex)
    r = exif_gps(p)
    assert r and abs(r["latitude"] - 17.385) < 1e-3 and r["source"] == "image_exif"


# ---------- 10/16/17 operators, persistence, demo mode
def test_operator_change_applies_to_future_alerts_and_persists(tmp_path):
    st = make_state(tmp_path)
    st.db.execute("UPDATE operators SET phone=?, opt_in=1 WHERE id=1", ("+919876543210",))
    eid = st.db.insert_event(person_count=1, confidence_pct=90.0, detected_at="2026-12-01T10:00:00+05:30", mode="demo")
    st.alerts.process_event(eid)
    logs = st.db.query("SELECT recipient_masked FROM notification_logs")
    assert logs and all(l["recipient_masked"] == mask_phone("+919876543210") for l in logs)
    db2 = Database(tmp_path / "t.db", st.cfg.default_settings())     # "restart"
    db2.ensure_default_operator("+917416021172")                      # env value must NOT override the DB
    assert db2.active_operators()[0]["phone"] == "+919876543210"


def test_default_operator_seeded_from_env_only_once(tmp_path):
    st = make_state(tmp_path)
    assert st.db.active_operators()[0]["phone"] == "+917416021172"


def test_demo_mode_sends_nothing(tmp_path):
    prov = MockProvider()
    st = make_state(tmp_path, provider=prov)
    eid = st.db.insert_event(person_count=1, confidence_pct=90.0, detected_at="2026-12-01T10:00:00+05:30", mode="demo")
    st.alerts.process_event(eid)
    assert prov.calls == []
    assert {r["status"] for r in st.db.query("SELECT status FROM notification_logs")} == {"simulated"}
    assert st.db.get_event(eid)["alert_status"] == "simulated"


def test_phone_validation_and_masking():
    assert validate_e164("+917416021172") and not validate_e164("7416021172") and not validate_e164("+0123")
    assert mask_phone("+917416021172") == "+91********72"


# ---------- 11/12 messaging success + failure (mocked provider)
def _live_event(st):
    return st.db.insert_event(person_count=1, confidence_pct=94.8, detected_at="2026-12-01T10:00:00+05:30", mode="live",
                              latitude=17.385, longitude=78.4867, location_source="browser", location_type="camera_location",
                              location_name="Test Road", maps_link=maps_link(17.385, 78.4867))


def test_live_success_is_accepted_not_delivered_until_callback(tmp_path):
    prov = MockProvider()
    st = make_state(tmp_path, provider=prov)
    go_live(st)
    st.db.set_settings({"reverse_geocoding": False})
    eid = _live_event(st)
    st.alerts.process_event(eid)
    assert {c["channel"] for c in prov.calls} == {"whatsapp", "sms"}
    wa = next(c for c in prov.calls if c["channel"] == "whatsapp")
    assert wa["to"] == "+917416021172" and "SAR-" in wa["body"] and "94.8%" in wa["body"]
    assert "https://www.google.com/maps?q=17.385000,78.486700" in wa["body"]
    assert wa["media_url"].startswith("https://example.test/api/media/SAR-")
    assert {r["status"] for r in st.db.query("SELECT status FROM notification_logs")} == {"queued"}
    assert st.db.get_event(eid)["alert_status"] == "sent"                # not "delivered"
    assert st.alerts.apply_provider_status("SM1", "delivered")
    assert st.db.get_event(eid)["alert_status"] == "delivered"
    assert map_provider_status("undelivered") == "failed"


def test_live_failure_retry_then_success_and_permanent_failure(tmp_path):
    prov = MockProvider([ProviderError("HTTP 503", retryable=True)])
    st = make_state(tmp_path, provider=prov)
    go_live(st)
    st.db.set_settings({"reverse_geocoding": False, "sms_enabled": False})
    eid = _live_event(st)
    st.alerts.process_event(eid)
    log = st.db.query("SELECT * FROM notification_logs")[0]
    assert log["status"] == "retrying" and log["attempts"] == 1
    st.db.update_notification(log["id"], next_retry=time.time() - 1)
    st.alerts._run_due_retries()
    assert st.db.query("SELECT * FROM notification_logs")[0]["status"] == "queued"
    # SMS: non-retryable failure goes straight to failed history
    st.db.set_settings({"sms_enabled": True, "whatsapp_enabled": False})
    prov.outcomes = [ProviderError("invalid number", retryable=False)]
    st.alerts.process_event(_live_event(st))
    failed = st.db.query("SELECT * FROM notification_logs WHERE status='failed'")
    assert len(failed) == 1 and failed[0]["channel"] == "sms" and "invalid" in failed[0]["error"]


def test_live_blocked_without_optin_or_enable(tmp_path):
    prov = MockProvider()
    st = make_state(tmp_path, provider=prov)
    go_live(st, opt_in=False)
    st.alerts.process_event(_live_event(st))
    assert prov.calls == [] and {r["status"] for r in st.db.query("SELECT status FROM notification_logs")} == {"skipped"}
    st.db.set_settings({"live_alerts_enabled": False})
    st.db.execute("DELETE FROM notification_logs")
    st.alerts.process_event(_live_event(st))
    assert prov.calls == []


def test_event_without_location_still_alerts(tmp_path):
    prov = MockProvider()
    st = make_state(tmp_path, provider=prov)
    go_live(st)
    eid = st.db.insert_event(person_count=1, confidence_pct=77.0, detected_at="2026-12-01T10:00:00+05:30", mode="live")
    st.alerts.process_event(eid)
    assert prov.calls and "Location unavailable" in prov.calls[0]["body"]


def test_signed_media_and_tokens():
    sig = sign_media("k", "SAR-0001", "annotated", int(time.time()) + 60)
    assert verify_media("k", "SAR-0001", "annotated", int(time.time()) + 60, sign_media("k", "SAR-0001", "annotated", int(time.time()) + 60))
    assert not verify_media("k", "SAR-0002", "annotated", int(time.time()) + 60, sig)
    assert not verify_media("k", "SAR-0001", "annotated", int(time.time()) - 5, sign_media("k", "SAR-0001", "annotated", int(time.time()) - 5))
    t = make_token("k", "admin", "admin")
    assert verify_token("k", t)["r"] == "admin" and verify_token("other", t) is None and verify_token("k", t[:-2] + "xx") is None


def test_twilio_signature_algorithm():
    import base64, hashlib, hmac
    url, params = "https://x.test/hook", {"MessageSid": "SM1", "MessageStatus": "delivered"}
    sig = base64.b64encode(hmac.new(b"tok", (url + "MessageSidSM1MessageStatusdelivered").encode(), hashlib.sha1).digest()).decode()
    assert validate_twilio_signature("tok", url, params, sig) and not validate_twilio_signature("tok", url, params, "bad")


# ---------- 13/14 camera + model failures
def test_camera_disconnection_is_handled_and_released():
    src = VideoSource("webcam", 98, reconnect_delay=0.1).start()
    assert wait_for(lambda: src.status == "reconnecting", 5)
    assert src.read(timeout=0.2) is None
    src.stop()
    assert src.status == "stopped"


def test_stream_url_validation():
    assert validate_stream_url("rtsp://192.168.1.5:554/live")
    for bad in ("file:///etc/passwd", "ftp://x", "nonsense", ""):
        try:
            validate_stream_url(bad)
            raise AssertionError(bad)
        except ValueError:
            pass


def test_missing_model(tmp_path):
    try:
        Detector(tmp_path / "nope.pt")
        raise AssertionError("expected ModelNotFoundError")
    except ModelNotFoundError:
        pass
    assert inspect_model(tmp_path / "nope.pt")["status"] == "missing"


def test_class_mapping_verification():
    assert find_person_class({0: "person", 2: "car"}) == 0
    assert find_person_class({5: "Person"}) == 5
    try:
        find_person_class({0: "car", 1: "dog"})
        raise AssertionError
    except ClassMappingError:
        pass


def test_session_reports_missing_model(tmp_path):
    st = make_state(tmp_path)
    st.session.detector_factory = Detector            # real class -> file missing
    st.session.start("webcam", 0)
    assert wait_for(lambda: st.session.stats["state"] == "error")
    assert "not found" in st.session.stats["error"].lower()


# ---------- 15 uploads (image + video through the real pipeline with the fake detector)
def test_image_pipeline(tmp_path):
    st = make_state(tmp_path)
    FakeDetector.script = staticmethod(lambda i: [PERSON])
    p = tmp_path / "x.jpg"
    cv2.imwrite(str(p), np.full((480, 640, 3), 80, np.uint8))
    img, ann, dets, ms = process_image(p, st.db.all_settings(), FakeDetector(), st.events, st.locs)
    assert len(dets) == 1 and ann.shape == img.shape and not np.array_equal(img, ann)  # box drawn


def test_video_pipeline_creates_one_event_with_progress(tmp_path):
    st = make_state(tmp_path)
    FakeDetector.script = staticmethod(lambda i: [PERSON])
    v = tmp_path / "v.mp4"
    w = cv2.VideoWriter(str(v), cv2.VideoWriter_fourcc(*"mp4v"), 10, (320, 240))
    for _ in range(30):
        w.write(np.full((240, 320, 3), 60, np.uint8))
    w.release()
    st.alerts.start()
    jid = st.jobs.start(v, [{"t": 0, "latitude": 17.3, "longitude": 78.4, "altitude_agl_m": None, "yaw_deg": None, "pitch_down_deg": None, "hfov_deg": None}])
    assert wait_for(lambda: st.jobs.jobs[jid]["state"] in ("done", "error"))
    j = st.jobs.jobs[jid]
    assert j["state"] == "done", j["error"]
    assert j["progress"] == 1.0 and len(j["events"]) == 1 and j["output"]
    ev = st.db.query("SELECT * FROM detection_events")[0]
    assert ev["location_type"] == "drone_location"       # synchronized telemetry used, labelled as drone position
