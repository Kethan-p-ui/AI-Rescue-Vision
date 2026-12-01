# Testing report (honest status)

Environment where tests were executed: Linux sandbox, Python 3.12, **no network, no GPU, no webcam, no pytest/FastAPI/torch/ultralytics installed**.
Because of this, the real YOLO model and the HTTP layer could **not** be exercised there. Tests that need them are written but marked *not run*.

## Executed and passing — `backend/tests/test_core.py` (29 tests, run with a stand-in runner)
The real pipeline (EventGate, EventService, DB, AlertService, LocationService, VideoJobs, camera thread) was run with a **fake detector** returning scripted detections, a fake frame source, and a **mock messaging provider**. No real message was sent.

| # | Scenario | Status | Notes |
|---|---|---|---|
| 1 | No person | ✅ verified | fake detector → 0 events |
| 2 | One person | ✅ verified | 60 frames → exactly 1 event, SAR-0001, confidence 94.8 stored |
| 3 | Multiple persons | ✅ verified | person_count=2, 2 `detected_persons` rows |
| 4 | Low confidence | ⚠️ partial | pipeline honours threshold; the model's own `conf` filtering not tested |
| 5 | Small / partially visible person | ❌ not tested | needs real YOLO weights + imagery |
| 6 | Automatic image capture | ✅ verified | annotated, original, crop files written |
| 7 | Valid GPS | ✅ verified (service level) | browser permission prompt itself not tested |
| 8 | GPS permission denied | ✅ verified (service level) | event + alert still created, "Location unavailable" |
| 9 | Duplicate prevention | ✅ verified | cooldown, ID-switch overlap, consecutive frames |
| 10 | Operator number changed | ✅ verified (DB/alerts) | API variant written, not run |
| 11 | WhatsApp success / failure | ✅ verified with mock | success=`queued` not delivered; webhook → delivered; retry + permanent failure. **Real Twilio untested** |
| 12 | SMS success / failure | ✅ verified with mock | as above |
| 13 | Camera disconnection | ✅ verified | non-existent device → `reconnecting`, clean stop |
| 14 | Missing model | ✅ verified | `ModelNotFoundError`, health = `missing`, session state `error` |
| 15 | Image & video upload | ⚠️ partial | image/video processing verified with fake detector + synthetic video; HTTP upload tests written, not run |
| 16 | Restart persistence | ✅ verified | DB re-opened; env phone does not override DB |
| 17 | Demo mode w/o credentials | ✅ verified | statuses `simulated`, provider never called |
| 18 | Unauthorized operator settings | 📝 written, not run | `test_api.py` |

Also verified: E.164 validation, phone masking, signed tokens/media links, Twilio signature algorithm, flat-terrain projection maths (nadir and 45° oblique cases), NMEA parsing, EXIF GPS reading, stream-URL validation (rejects `file://`), class-mapping check, VisDrone→YOLO conversion (manual run on synthetic data).

## Written but NOT run — `backend/tests/test_api.py` (10 tests)
Auth, 401/403 on operator settings, operator change, test-alert confirmation, history/CSV/map markers (no marker without coordinates), location endpoints, image upload validation, signed media links, missing-model start → 503, "Not evaluated" performance. Run with `pytest backend/tests` after `setup.bat`; expect possible small fixes.

## Frontend
All 14 JS/JSX files pass an esbuild syntax check. `npm install`, `vite build` and the UI were **not run** (no network). Leaflet map, geolocation prompt, WebSocket toasts, drag-and-drop and Windows batch scripts are untested.

## Not tested at all
Real YOLOv8n inference/accuracy/FPS, CUDA, real webcam & RTSP streams, real Twilio WhatsApp/SMS and image attachment, Nominatim lookups, Windows 10/11, browser geolocation, drone telemetry from real hardware, the training scripts end-to-end (only syntax + dataset converter).

## Recommended first run on your laptop
1. `setup.bat`, `run.bat`; open `/api/health` → model should be `ready`.
2. `pytest backend/tests`.
3. Demo mode → Live Detection → stand in front of the camera → check history, map marker (labelled simulated), simulated notification.
4. Upload a test photo with people; try one with GPS EXIF.
5. Only then configure Twilio and a tunnel.
