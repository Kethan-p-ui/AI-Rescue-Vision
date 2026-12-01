"""SQLite access layer with versioned migrations. Thread-safe (one lock, short-lived connections)."""
import json
import sqlite3
import threading
from pathlib import Path

from .security import hash_password
from .utils import mask_phone, now_iso

MIGRATIONS = [
    # ---- v1 ----
    """
    CREATE TABLE users(
        id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'viewer', created_at TEXT NOT NULL);
    CREATE TABLE operators(
        id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT UNIQUE NOT NULL,
        whatsapp_enabled INTEGER NOT NULL DEFAULT 1, sms_enabled INTEGER NOT NULL DEFAULT 1,
        opt_in INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
    CREATE TABLE detection_events(
        id INTEGER PRIMARY KEY, detection_id TEXT UNIQUE, track_id INTEGER, person_count INTEGER NOT NULL,
        confidence_pct REAL NOT NULL, bbox_json TEXT, camera_source TEXT, source_kind TEXT, mode TEXT,
        detected_at TEXT NOT NULL, image_path TEXT, original_path TEXT, crop_path TEXT,
        latitude REAL, longitude REAL, location_accuracy REAL, location_source TEXT,
        location_type TEXT NOT NULL DEFAULT 'unavailable', location_timestamp TEXT, location_name TEXT,
        maps_link TEXT, alert_status TEXT NOT NULL DEFAULT 'pending',
        verification_status TEXT NOT NULL DEFAULT 'unverified', notes TEXT);
    CREATE INDEX idx_events_time ON detection_events(detected_at);
    CREATE TABLE detected_persons(
        id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES detection_events(id) ON DELETE CASCADE,
        track_id INTEGER, confidence_pct REAL NOT NULL, x1 REAL, y1 REAL, x2 REAL, y2 REAL);
    CREATE TABLE captured_images(
        id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES detection_events(id) ON DELETE CASCADE,
        kind TEXT NOT NULL, path TEXT NOT NULL, created_at TEXT NOT NULL);
    CREATE TABLE gps_locations(
        id INTEGER PRIMARY KEY, event_id INTEGER REFERENCES detection_events(id) ON DELETE CASCADE,
        latitude REAL NOT NULL, longitude REAL NOT NULL, accuracy REAL, altitude REAL,
        source TEXT NOT NULL, location_type TEXT NOT NULL, timestamp TEXT NOT NULL);
    CREATE TABLE notification_logs(
        id INTEGER PRIMARY KEY, event_id INTEGER REFERENCES detection_events(id) ON DELETE CASCADE,
        operator_id INTEGER, channel TEXT NOT NULL, recipient_masked TEXT NOT NULL,
        status TEXT NOT NULL, provider TEXT, provider_sid TEXT, attempts INTEGER NOT NULL DEFAULT 0,
        error TEXT, message TEXT, is_test INTEGER NOT NULL DEFAULT 0, next_retry REAL,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
    CREATE TABLE app_settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
    CREATE TABLE rescue_verification(
        id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES detection_events(id) ON DELETE CASCADE,
        status TEXT NOT NULL, changed_by TEXT, note TEXT, changed_at TEXT NOT NULL);
    """,
    # ---- v2 ----
    """
    ALTER TABLE detection_events ADD COLUMN ai_summary TEXT;
    ALTER TABLE detection_events ADD COLUMN ai_analyzed_at TEXT;
    """,
]


class Database:
    def __init__(self, path, defaults: dict = None):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.defaults = defaults or {}
        self.lock = threading.RLock()
        self._migrate()

    # ---- low level ----
    def _conn(self):
        c = sqlite3.connect(self.path, timeout=30, check_same_thread=False)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        return c

    def execute(self, sql, params=()):
        with self.lock:
            c = self._conn()
            try:
                cur = c.execute(sql, params)
                c.commit()
                return cur.lastrowid
            finally:
                c.close()

    def query(self, sql, params=()):
        with self.lock:
            c = self._conn()
            try:
                return [dict(r) for r in c.execute(sql, params).fetchall()]
            finally:
                c.close()

    def one(self, sql, params=()):
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def _migrate(self):
        with self.lock:
            c = self._conn()
            try:
                c.execute("CREATE TABLE IF NOT EXISTS schema_version(version INTEGER NOT NULL)")
                row = c.execute("SELECT MAX(version) v FROM schema_version").fetchone()
                current = row["v"] or 0
                for i, script in enumerate(MIGRATIONS, start=1):
                    if i > current:
                        c.executescript(script)
                        c.execute("INSERT INTO schema_version(version) VALUES (?)", (i,))
                c.commit()
            finally:
                c.close()

    # ---- settings ----
    def all_settings(self) -> dict:
        s = dict(self.defaults)
        for r in self.query("SELECT key, value FROM app_settings"):
            try:
                s[r["key"]] = json.loads(r["value"])
            except ValueError:
                pass
        return s

    def set_settings(self, values: dict):
        for k, v in values.items():
            self.execute("INSERT INTO app_settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                         (k, json.dumps(v)))

    # ---- users / operators ----
    def ensure_admin(self, username, password):
        if not self.one("SELECT id FROM users WHERE username=?", (username,)):
            self.execute("INSERT INTO users(username,password_hash,role,created_at) VALUES(?,?,?,?)",
                         (username, hash_password(password), "admin", now_iso()))

    def ensure_default_operator(self, phone):
        """Seed the env phone ONLY when the table is empty; afterwards the DB is authoritative."""
        if not self.one("SELECT id FROM operators LIMIT 1") and phone:
            self.execute("INSERT INTO operators(name,phone,opt_in,created_at) VALUES(?,?,0,?)",
                         ("Default rescue operator", phone, now_iso()))

    def active_operators(self):
        return self.query("SELECT * FROM operators WHERE active=1 ORDER BY id")

    # ---- events ----
    def insert_event(self, **f) -> int:
        cols = ",".join(f)
        eid = self.execute(f"INSERT INTO detection_events({cols}) VALUES({','.join('?' * len(f))})", tuple(f.values()))
        self.execute("UPDATE detection_events SET detection_id=? WHERE id=?", (f"SAR-{eid:04d}", eid))
        return eid

    def update_event(self, event_id, **f):
        if f:
            self.execute(f"UPDATE detection_events SET {','.join(k + '=?' for k in f)} WHERE id=?", (*f.values(), event_id))

    def get_event(self, event_id=None, detection_id=None):
        if detection_id:
            return self.one("SELECT * FROM detection_events WHERE detection_id=?", (detection_id,))
        return self.one("SELECT * FROM detection_events WHERE id=?", (event_id,))

    # ---- notifications ----
    def create_notification(self, event_id, operator, channel, status, message, error=None, is_test=False, provider=None):
        ts = now_iso()
        return self.execute(
            "INSERT INTO notification_logs(event_id,operator_id,channel,recipient_masked,status,provider,error,message,is_test,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (event_id, operator["id"], channel, mask_phone(operator["phone"]), status, provider, error, message, int(is_test), ts, ts))

    def update_notification(self, log_id, **f):
        f["updated_at"] = now_iso()
        self.execute(f"UPDATE notification_logs SET {','.join(k + '=?' for k in f)} WHERE id=?", (*f.values(), log_id))

    def recompute_alert_status(self, event_id):
        if event_id is None:
            return
        statuses = {r["status"] for r in self.query("SELECT status FROM notification_logs WHERE event_id=? AND is_test=0", (event_id,))}
        if not statuses:
            return
        for label, group in (("delivered", {"delivered"}), ("sent", {"queued", "sent"}), ("pending", {"pending", "retrying"}),
                             ("failed", {"failed"}), ("simulated", {"simulated"}), ("skipped", {"skipped"})):
            if statuses & group:
                self.update_event(event_id, alert_status=label)
                return
