"""API tests (FastAPI TestClient). Messaging is always mocked - no real message is ever sent."""
import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.main import create_app

from .helpers import PERSON, FakeDetector, MockProvider, make_state


@pytest.fixture()
def env(tmp_path):
    prov = MockProvider()
    st = make_state(tmp_path, provider=prov)
    client = TestClient(create_app(st))
    return st, client, prov


def login(client, user="admin", pw="s3cret!"):
    r = client.post("/api/auth/login", json={"username": user, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_login_rejects_bad_password(env):
    _, c, _ = env
    assert c.post("/api/auth/login", json={"username": "admin", "password": "nope"}).status_code == 401


def test_unauthorized_access_to_operator_settings(env):          # scenario 18
    st, c, _ = env
    assert c.get("/api/operators").status_code == 401
    assert c.post("/api/operators", json={"name": "x", "phone": "+919876543210"}).status_code == 401
    st.db.execute("INSERT INTO users(username,password_hash,role,created_at) VALUES('viewer','x','viewer','now')")
    from backend.security import hash_password
    st.db.execute("UPDATE users SET password_hash=? WHERE username='viewer'", (hash_password("viewpass"),))
    h = login(c, "viewer", "viewpass")
    assert c.put("/api/operators/1", json={"phone": "+919876543210"}, headers=h).status_code == 403
    assert c.put("/api/settings", json={"confidence_threshold": 0.5}, headers=h).status_code == 403
    listed = c.get("/api/operators", headers=h).json()
    assert "phone" not in listed[0] and listed[0]["phone_masked"].startswith("+91")   # masked for non-admins


def test_operator_number_can_be_changed(env):                    # scenario 10
    st, c, _ = env
    h = login(c)
    ops = c.get("/api/operators", headers=h).json()
    assert ops[0]["phone"] == "+917416021172"                    # default
    assert c.put(f"/api/operators/{ops[0]['id']}", json={"phone": "+919876543210"}, headers=h).json()["phone"] == "+919876543210"
    assert c.put(f"/api/operators/{ops[0]['id']}", json={"phone": "12345"}, headers=h).status_code == 422
    assert c.post("/api/operators", json={"name": "B", "phone": "+919876543210"}, headers=h).status_code == 409
    assert c.post("/api/operators", json={"name": "B", "phone": "+14155550123"}, headers=h).status_code == 201


def test_test_alert_requires_confirmation_and_is_simulated_in_demo(env):
    st, c, prov = env
    h = login(c)
    assert c.post("/api/operators/1/test", json={}, headers=h).status_code == 400
    r = c.post("/api/operators/1/test", json={"confirm": True}, headers=h)
    assert r.status_code == 200 and {x["status"] for x in r.json()["results"]} == {"simulated"} and prov.calls == []


def test_history_detail_status_csv_and_markers(env):
    st, c, _ = env
    h = login(c)
    a = st.db.insert_event(person_count=1, confidence_pct=91.2, detected_at="2026-12-01T10:00:00+05:30", mode="live",
                           latitude=17.38, longitude=78.48, location_source="browser", location_type="camera_location")
    st.db.insert_event(person_count=2, confidence_pct=70.0, detected_at="2026-12-01T10:05:00+05:30", mode="live")  # no location
    rows = c.get("/api/detections", headers=h).json()
    assert rows["total"] == 2
    assert len(c.get("/api/map/markers", headers=h).json()) == 1        # no marker without coordinates
    assert c.get("/api/detections?has_location=false", headers=h).json()["total"] == 1
    assert c.put("/api/detections/SAR-0001/status", json={"status": "in_progress"}, headers=h).status_code == 200
    d = c.get("/api/detections/SAR-0001", headers=h).json()
    assert d["verification_status"] == "in_progress" and d["verification_history"][0]["changed_by"] == "admin"
    csv_text = c.get("/api/detections/export/csv", headers=h).text
    assert "SAR-0001" in csv_text and "+917416021172" not in csv_text


def test_location_endpoints(env):
    st, c, _ = env
    h = login(c)
    assert c.post("/api/location", json={"latitude": 95, "longitude": 10}, headers=h).status_code == 422
    assert c.post("/api/location", json={"latitude": 17.4, "longitude": 78.5, "accuracy": 8}, headers=h).status_code == 200
    cur = c.get("/api/location/current", headers=h).json()
    assert cur["location_type"] == "camera_location" and cur["accuracy"] == 8


def test_image_upload_and_validation(env):                       # scenario 15
    st, c, _ = env
    h = login(c)
    FakeDetector.script = staticmethod(lambda i: [PERSON])
    ok, buf = cv2.imencode(".jpg", np.full((240, 320, 3), 100, np.uint8))
    r = c.post("/api/detect/image", files={"file": ("a.jpg", buf.tobytes(), "image/jpeg")}, headers=h)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["person_count"] == 1 and j["detection_id"] == "SAR-0001"
    assert c.get(j["annotated_url"], headers=h).status_code == 200
    assert c.post("/api/detect/image", files={"file": ("a.exe", b"MZ", "application/octet-stream")}, headers=h).status_code == 415
    assert c.post("/api/detect/image", files={"file": ("a.jpg", b"not an image", "image/jpeg")}, headers=h).status_code == 422


def test_signed_media_link(env):
    st, c, _ = env
    from backend.security import sign_media
    import time
    h = login(c)
    FakeDetector.script = staticmethod(lambda i: [PERSON])
    ok, buf = cv2.imencode(".jpg", np.full((240, 320, 3), 100, np.uint8))
    c.post("/api/detect/image", files={"file": ("a.jpg", buf.tobytes(), "image/jpeg")}, headers=h)
    exp = int(time.time()) + 60
    good = f"/api/media/SAR-0001/annotated?exp={exp}&sig={sign_media(st.cfg.secret_key, 'SAR-0001', 'annotated', exp)}"
    assert c.get(good).status_code == 200                           # provider can fetch without a login
    assert c.get(good.replace("annotated", "original", 1)).status_code == 403
    assert c.get("/api/detections/SAR-0001/image").status_code == 401  # but plain access needs auth


def test_health_reports_missing_model_without_crashing(tmp_path):
    from backend.settings import Config
    from backend.state import AppState
    st = AppState(Config(storage_dir=tmp_path / "s", database_path=tmp_path / "d.db", model_path=tmp_path / "none.pt", secret_key="k"))
    c = TestClient(create_app(st))
    h = c.get("/api/health").json()
    assert h["model"]["status"] == "missing"
    token = c.post("/api/auth/login", json={"username": "admin", "password": "admin123"}).json()["token"]
    r = c.post("/api/detection/start", json={"source": "webcam"}, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 503 and "not" in r.json()["detail"].lower()


def test_performance_not_evaluated(env):
    _, c, _ = env
    p = c.get("/api/performance", headers=login(c)).json()
    assert p["evaluation"] is None                                   # never fabricated


def test_grok_scene_analysis_endpoint(env, monkeypatch):
    st, c, _ = env
    h = login(c)
    FakeDetector.script = staticmethod(lambda i: [PERSON])
    ok, buf = cv2.imencode(".jpg", np.full((240, 320, 3), 100, np.uint8))
    c.post("/api/detect/image", files={"file": ("a.jpg", buf.tobytes(), "image/jpeg")}, headers=h)
    # Without XAI_API_KEY configured, returns 503 cleanly
    st.cfg.xai_api_key = ""
    assert c.post("/api/detections/SAR-0001/analyze", headers=h).status_code == 503
    # With mocked Grok analysis, stores and caches the summary
    st.cfg.xai_api_key = "xai-test-key"
    monkeypatch.setattr("backend.routes.data.analyze_image", lambda *a, **kw: "• Standing person\n• Open terrain\n• None\n• Verify")
    r1 = c.post("/api/detections/SAR-0001/analyze", headers=h)
    assert r1.status_code == 200 and "Standing person" in r1.json()["ai_summary"] and r1.json()["cached"] is False
    r2 = c.post("/api/detections/SAR-0001/analyze", headers=h)
    assert r2.status_code == 200 and r2.json()["cached"] is True
