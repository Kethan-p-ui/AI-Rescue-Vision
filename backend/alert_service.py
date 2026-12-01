"""Background notification service: WhatsApp + SMS (Twilio) with queue, retries and honest status tracking.

Status meanings (notification_logs.status):
  pending    waiting to be sent             retrying  last attempt failed, will retry
  queued     ACCEPTED by the provider - this is NOT delivery
  delivered  confirmed by the provider's status callback
  failed     permanently failed             simulated demo mode, nothing was sent
  skipped    not attempted (live alerts disabled / no opt-in / not configured)
"""
import base64
import hashlib
import hmac
import json
import logging
import queue
import threading
import time

from .gps_service import TYPE_LABELS, ReverseGeocoder
from .security import sign_media
from .utils import directions_link, mask_phone, maps_link, valid_coords

log = logging.getLogger("alerts")
MAX_ATTEMPTS = 3
BACKOFF_S = 30


class ProviderError(Exception):
    def __init__(self, message, retryable=True):
        super().__init__(message)
        self.retryable = retryable


class SimulatedProvider:
    name = "simulated"

    def send(self, channel, to, body, media_url=None, **_):
        return {"sid": f"SIM-{int(time.time() * 1000) % 10**8}", "status": "simulated"}


class TwilioProvider:
    name = "twilio"

    def __init__(self, cfg):
        self.cfg = cfg

    def send(self, channel, to, body, media_url=None, status_callback=None, content_sid=None, content_vars=None):
        import requests
        c = self.cfg
        if not c.twilio_configured(channel):
            raise ProviderError(f"Twilio {channel} credentials are not configured", retryable=False)
        data = {"To": f"whatsapp:{to}" if channel == "whatsapp" else to,
                "From": c.twilio_whatsapp_from if channel == "whatsapp" else c.twilio_sms_from}
        if channel == "whatsapp" and not data["From"].startswith("whatsapp:"):
            data["From"] = "whatsapp:" + data["From"]
        if content_sid:  # approved WhatsApp template (needed outside the 24 h session window)
            data["ContentSid"], data["ContentVariables"] = content_sid, json.dumps(content_vars or {})
        else:
            data["Body"] = body
            if media_url and channel == "whatsapp":
                data["MediaUrl"] = media_url
        if status_callback:
            data["StatusCallback"] = status_callback
        try:
            r = requests.post(f"https://api.twilio.com/2010-04-01/Accounts/{c.twilio_sid}/Messages.json",
                              data=data, auth=(c.twilio_sid, c.twilio_token), timeout=15)
        except requests.RequestException as e:
            raise ProviderError(f"Network error: {e.__class__.__name__}") from e
        if r.status_code >= 400:
            try:
                msg = r.json().get("message", r.text[:200])
            except ValueError:
                msg = r.text[:200]
            raise ProviderError(f"Twilio HTTP {r.status_code}: {msg}", retryable=r.status_code >= 500 or r.status_code == 429)
        j = r.json()
        return {"sid": j.get("sid"), "status": j.get("status", "queued")}


def validate_twilio_signature(token, url, params: dict, signature: str) -> bool:
    payload = url + "".join(k + params[k] for k in sorted(params))
    digest = base64.b64encode(hmac.new(token.encode(), payload.encode(), hashlib.sha1).digest()).decode()
    return hmac.compare_digest(digest, signature or "")


def map_provider_status(s: str) -> str:
    s = (s or "").lower()
    if s in ("delivered", "read"):
        return "delivered"
    if s in ("failed", "undelivered", "canceled"):
        return "failed"
    return "queued"


class AlertService:
    def __init__(self, db, cfg, live_provider=None, geocoder=None):
        self.db, self.cfg = db, cfg
        self.live_provider = live_provider or TwilioProvider(cfg)
        self.simulated = SimulatedProvider()
        self.geocoder = geocoder or ReverseGeocoder()
        self.bus = None
        self.q = queue.Queue()
        self._stop = False
        self._thread = threading.Thread(target=self._loop, daemon=True)

    # ---- lifecycle
    def start(self):
        if not self._thread.is_alive():
            self._thread.start()

    def stop(self):
        self._stop = True

    def submit(self, event_id, notify=True):
        self.q.put(("event", event_id, notify))

    def _loop(self):
        while not self._stop:
            try:
                job = self.q.get(timeout=1)
            except queue.Empty:
                job = None
            try:
                if job:
                    self.process_event(job[1], job[2])
                self._run_due_retries()
            except Exception:
                log.exception("alert worker error")

    # ---- readiness
    def live_status(self, s=None):
        s = s or self.db.all_settings()
        return {"mode": s["mode"], "live_alerts_enabled": bool(s["live_alerts_enabled"]),
                "whatsapp_configured": self.cfg.twilio_configured("whatsapp"), "sms_configured": self.cfg.twilio_configured("sms"),
                "public_media_url": bool(self.cfg.public_base_url)}

    def _live_block_reason(self, channel, s, op):
        if not s["live_alerts_enabled"]:
            return "Live alerts are disabled (enable them in Operator Settings)"
        if not self.cfg.twilio_configured(channel):
            return f"{channel} credentials are not configured in .env"
        if not op["opt_in"]:
            return "Recipient opt-in has not been recorded for this operator"
        return None

    # ---- message building
    def media_url(self, detection_id, kind="annotated", ttl=48 * 3600):
        if not self.cfg.public_base_url:
            return None
        exp = int(time.time()) + ttl
        sig = sign_media(self.cfg.secret_key, detection_id, kind, exp)
        return f"{self.cfg.public_base_url}/api/media/{detection_id}/{kind}?exp={exp}&sig={sig}"

    def build_message(self, ev, channel, image_url):
        if ev.get("detection_id") == "SAR-TEST":
            return ("[DEMO] " if ev.get("mode") == "demo" else "") + (
                "AI Rescue Vision TEST message. No person was detected; this only verifies that alerts reach this number.")
        has_loc = valid_coords(ev.get("latitude"), ev.get("longitude"))
        loc_lines = ["Location: Location unavailable"]
        if has_loc:
            loc_lines = [f"Location: {ev['latitude']:.6f}, {ev['longitude']:.6f}"]
            if ev.get("location_name"):
                loc_lines.append(f"Place: {ev['location_name']}")
            loc_lines.append(f"Location type: {TYPE_LABELS.get(ev['location_type'], ev['location_type'])}")
            if ev.get("location_accuracy"):
                loc_lines.append(f"Accuracy: +/-{ev['location_accuracy']:.0f} m")
            loc_lines.append(f"Google Maps: {maps_link(ev['latitude'], ev['longitude'])}")
            loc_lines.append(f"Directions: {directions_link(ev['latitude'], ev['longitude'])}")
        when = ev["detected_at"].replace("T", " ")
        head = "SEARCH AND RESCUE ALERT\n" if channel == "sms" else "\U0001F6A8 SEARCH AND RESCUE ALERT \U0001F6A8\n\n"
        demo = "[DEMO / SIMULATED]\n" if ev.get("mode") == "demo" else ""
        img = ("Detected image: Attached" if channel == "whatsapp" and image_url else
               f"Detected image: {image_url}" if image_url else "Detected image: view in dashboard")
        return (f"{demo}{head}Possible human detected by AI Rescue Vision.\n\n"
                f"Detection ID: {ev['detection_id']}\nPersons detected: {ev['person_count']}\n"
                f"Detection confidence: {ev['confidence_pct']:.1f}%\nDate/Time: {when}\n"
                + "\n".join(loc_lines) + f"\nSource: {ev.get('camera_source') or 'n/a'}\n\n{img}\n\n"
                "Status: Awaiting rescue operator verification.\nPlease review the detection and take appropriate action.")

    # ---- processing
    def process_event(self, event_id, notify=True):
        ev = self.db.get_event(event_id)
        if not ev:
            return
        s = self.db.all_settings()
        if (valid_coords(ev["latitude"], ev["longitude"]) and not ev["location_name"] and s.get("reverse_geocoding")
                and ev["location_type"] != "simulated"):
            name = self.geocoder.lookup(ev["latitude"], ev["longitude"], s["geocoder_user_agent"])
            if name:
                self.db.update_event(event_id, location_name=name)
                ev["location_name"] = name
        if not notify or not s["auto_alert"]:
            self.db.update_event(event_id, alert_status="not_requested")
            return
        operators = self.db.active_operators()
        if not operators:
            self.db.update_event(event_id, alert_status="no_operator")
            return
        image_url = self.media_url(ev["detection_id"])
        for op in operators:
            for ch in ("whatsapp", "sms"):
                if s[f"{ch}_enabled"] and op[f"{ch}_enabled"]:
                    self._create_and_send(ev, op, ch, s, image_url)
        self.db.recompute_alert_status(event_id)
        if self.bus:
            self.bus.publish({"type": "alert_update", "detection_id": ev["detection_id"]})

    def _create_and_send(self, ev, op, ch, s, image_url, is_test=False):
        body = self.build_message(ev, ch, image_url)
        live = s["mode"] == "live"
        reason = self._live_block_reason(ch, s, op) if live else None
        provider = self.live_provider if live else self.simulated
        log_id = self.db.create_notification(ev.get("id"), op, ch, "skipped" if reason else "pending", body, error=reason,
                                             is_test=is_test, provider=provider.name)
        if not reason:
            self._dispatch(log_id)
        return log_id

    def _dispatch(self, log_id):
        row = self.db.one("SELECT * FROM notification_logs WHERE id=?", (log_id,))
        op = self.db.one("SELECT * FROM operators WHERE id=?", (row["operator_id"],))
        s = self.db.all_settings()
        if not op:
            self.db.update_notification(log_id, status="failed", error="Operator no longer exists")
            return
        provider = self.live_provider if s["mode"] == "live" else self.simulated
        attempts = row["attempts"] + 1
        ev = self.db.get_event(row["event_id"]) if row["event_id"] else None
        try:
            callback = f"{self.cfg.public_base_url}/api/webhooks/twilio" if self.cfg.public_base_url else None
            image = self.media_url(ev["detection_id"]) if ev else None
            tmpl = self.cfg.twilio_whatsapp_content_sid if row["channel"] == "whatsapp" and provider.name == "twilio" else None
            vars_ = {"1": ev["detection_id"], "2": f"{ev['confidence_pct']:.1f}%", "3": ev["detected_at"],
                     "4": maps_link(ev["latitude"], ev["longitude"]) or "Location unavailable"} if (tmpl and ev) else None
            res = provider.send(row["channel"], op["phone"], row["message"], media_url=image, status_callback=callback,
                                content_sid=tmpl, content_vars=vars_)
            status = "simulated" if res["status"] == "simulated" else "queued"  # 'queued' = accepted, not delivered
            self.db.update_notification(log_id, status=status, provider_sid=res["sid"], attempts=attempts, error=None, next_retry=None)
        except ProviderError as e:
            if e.retryable and attempts < MAX_ATTEMPTS:
                self.db.update_notification(log_id, status="retrying", attempts=attempts, error=str(e),
                                            next_retry=time.time() + BACKOFF_S * 2 ** (attempts - 1))
            else:
                self.db.update_notification(log_id, status="failed", attempts=attempts, error=str(e), next_retry=None)
        except Exception as e:  # never let a bug kill the worker
            self.db.update_notification(log_id, status="failed", attempts=attempts, error=f"Unexpected: {e.__class__.__name__}")
        self.db.recompute_alert_status(row["event_id"])

    def _run_due_retries(self):
        for r in self.db.query("SELECT id FROM notification_logs WHERE status='retrying' AND next_retry<=?", (time.time(),)):
            self.db.update_notification(r["id"], status="pending")
            self._dispatch(r["id"])

    def retry_now(self, log_id):
        row = self.db.one("SELECT status FROM notification_logs WHERE id=?", (log_id,))
        if not row or row["status"] not in ("failed", "retrying", "skipped"):
            return False
        self.db.update_notification(log_id, status="pending", attempts=0, error=None)
        self._dispatch(log_id)
        return True

    # ---- test alert (admin, explicit confirmation enforced by the API)
    def send_test(self, operator, channels=("whatsapp", "sms")):
        s = self.db.all_settings()
        ev = {"id": None, "detection_id": "SAR-TEST", "person_count": 0, "confidence_pct": 0.0, "mode": s["mode"],
              "detected_at": time.strftime("%Y-%m-%d %H:%M:%S"), "camera_source": "TEST MESSAGE",
              "latitude": None, "longitude": None, "location_type": "unavailable"}
        out = []
        for ch in channels:
            if s[f"{ch}_enabled"] and operator[f"{ch}_enabled"]:
                lid = self._create_and_send(ev, operator, ch, s, None, is_test=True)
                out.append(self.db.one("SELECT id,channel,status,error FROM notification_logs WHERE id=?", (lid,)))
        return out

    # ---- provider status webhook
    def apply_provider_status(self, sid, status, error=None):
        row = self.db.one("SELECT id,event_id FROM notification_logs WHERE provider_sid=?", (sid,))
        if not row:
            return False
        mapped = map_provider_status(status)
        self.db.update_notification(row["id"], status=mapped, error=error if mapped == "failed" else None)
        self.db.recompute_alert_status(row["event_id"])
        return True
