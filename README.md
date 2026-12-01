# AI Rescue Vision
**AI-Based Real-Time Human Detection System for Search and Rescue Using YOLO**
B.Tech Final-Year Major Project · Batch MP-B03 · SIH ID SIH26218 · Information Technology · 2026–27

> Academic rescue-support prototype — **not** a certified emergency system. Every detection must be verified by a human. No facial recognition is used.

## What it does
Detects people (YOLOv8n, `person` class only) in a laptop webcam, uploaded images/videos, or an RTSP/HTTP drone/IP stream. For each *confirmed* person it saves the annotated frame (plus original and crop), records confidence, time and available location, builds a Google Maps link, stores everything in SQLite, shows a red marker on a Leaflet/OpenStreetMap map, and sends WhatsApp + SMS alerts through a background queue.

## Quick start (Windows 10/11)
1. Install **Python 3.11** (tick "Add to PATH") and **Node.js 18+**.
2. Put `yolov8n.pt` in `models/`.
3. Double-click `setup.bat` (venv, pip install, `.env`, frontend build).
4. Double-click `run.bat` → opens <http://127.0.0.1:8000>. Login: `admin` / `admin123` (**change `ADMIN_PASSWORD` in `.env`**).
5. *Live Detection → Start*. Tick "Share this device's GPS" for a real camera location, or stay in Demo mode for clearly labelled simulated coordinates.

NVIDIA GPU: before `setup.bat` run `pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121` inside the venv; CUDA is then used automatically, otherwise CPU.
API docs: <http://127.0.0.1:8000/docs>. Developer mode: `run_dev.bat` (UI on :5173).

## Demo mode vs live mode
| | Demo (default) | Live |
|---|---|---|
| Messages | Simulated, shown in Notification history, nothing sent | Real WhatsApp/SMS via Twilio |
| GPS | Real if available, else **SIMULATED** (labelled, dashed marker) | Real only; otherwise "Location unavailable" — never fabricated |
| Requirements | none | Twilio credentials in `.env`, *Enable live alerts* on, operator **opted in** |

Live alerts are off by default. Switch in *Operator Settings* (admin).

## Enabling real WhatsApp/SMS (Twilio)
1. Fill `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM`, `TWILIO_SMS_FROM` in `.env`.
2. WhatsApp sandbox: the operator must send the join code to the sandbox number first. Production: use an approved sender and template (`TWILIO_WHATSAPP_CONTENT_SID`, variables 1=ID, 2=confidence, 3=time, 4=map link). Note: template sends are text-only.
3. Image attachment and delivery receipts need a **public HTTPS URL** for this server (e.g. `ngrok http 8000`) in `PUBLIC_MEDIA_BASE_URL`. Images are served through time-limited, HMAC-signed links; the callback is `/api/webhooks/twilio` (signature verified).
4. *Operator Settings*: tick **opted in**, switch to Live, enable live alerts, press **Send test alert** (asks for confirmation).
Status honesty: `queued` = accepted by Twilio; **`delivered` is set only by Twilio's callback**. SMS cannot carry an image, so it contains a signed image link.

## Operators
The default `+917416021172` is seeded from `.env` **once**. Afterwards the database is authoritative: add/edit/delete numbers (E.164 validated), toggle WhatsApp/SMS per operator, no code changes. Numbers are masked everywhere except the admin's edit form.

## Location types (never confused)
`Camera location` (browser/mobile/NMEA GPS/manual/photo EXIF) · `Drone location` (telemetry) · `Estimated person location` (drone telemetry + yaw + pitch + altitude + camera FOV, flat-terrain pinhole model; **an estimate, accuracy not quantified; no lens-distortion or terrain model**) · `Simulated` (demo only) · `Unavailable` (alert still sent; no map marker).
Sources: browser geolocation (`/api/location`), external GPS (`GPS_SERIAL_PORT`, NMEA), drone telemetry (`POST /api/telemetry`), EXIF of uploaded photos, telemetry JSON uploaded with a video (`[{"t":0,"lat":..,"lon":..,"alt_agl":40,"yaw":90,"pitch":60,"hfov":84}]`), manual coordinates. Place names come from OpenStreetMap Nominatim (best-effort, cached, ≤1 req/s).
The `TargetGeolocator` interface (`gps_service.py`) lets you plug in a better (DEM/calibrated) estimator later.

## Duplicate-alert logic
ByteTrack IDs (Ultralytics) → a person is confirmed after `min_consecutive_frames` (default 3) → **one event per confirmed track** → same track silent for the cooldown (60 s) → optional re-alert → a *new* track overlapping a recently alerted box (ID switch) is treated as the same person. In tiled mode a simple IoU tracker is used. "Unique tracked persons" counts tracker IDs and can over-count; IDs are temporary labels, not identities.

## Project layout
`backend/` FastAPI (detector, camera, tracker, gps_service, alert_service, pipeline, database, routes/, tests/) · `frontend/` React+Vite+Tailwind · `training/` dataset conversion, train, evaluate · `storage/` captured data · `docs/` diagrams, test report, viva Q&A.

## Technical decisions
SQLite via stdlib `sqlite3` + versioned migrations (simple, no ORM needed) · tokens are HMAC-signed (stdlib) instead of a JWT library · media tags use `?token=` because `<img>`/MJPEG cannot send headers (8 h expiry; use HTTPS tunnel/VPN if exposed) · MJPEG for video, WebSocket for events · one `Detector` instance per live session/video job because ByteTrack state lives in the model · uploads are renamed to random IDs, size/type-checked and decoded before processing · stream URLs limited to rtsp/http(s).

## Training & evaluation
See `docs/TRAINING.md` (VisDrone/HERIDAL conversion, Colab, baseline-vs-fine-tuned comparison). The dashboard shows precision/recall/mAP **only** after `python training/evaluate.py` has run; otherwise "Not evaluated". The supplied `yolov8n.pt` is assumed to be the standard COCO model — its aerial performance is unverified.

## Tests
`pip install -r requirements.txt` then `pytest backend/tests`. Messaging is always mocked. See `docs/TESTING_REPORT.md` for what was and was not run.

## Known limitations
Webcam/CPU frame rate is modest with the default model; DirectShow camera scanning stops while detection is running; processed videos are written as H.264 if the OpenCV build supports it, else MP4V (some browsers can't play MP4V — download it); video upload cap 500 MB, images 25 MB.
