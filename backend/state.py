"""Application container wiring every service together."""
import threading

from .alert_service import AlertService
from .database import Database
from .detector import Detector
from .events import EventBus
from .gps_service import LocationService
from .pipeline import DetectionSession, EventService, VideoJobs
from .settings import Config


class AppState:
    def __init__(self, cfg: Config = None, detector_factory=None, source_factory=None, live_provider=None):
        self.cfg = cfg or Config()
        self.db = Database(self.cfg.database_path, self.cfg.default_settings())
        self.db.ensure_admin(self.cfg.admin_username, self.cfg.admin_password)
        self.db.ensure_default_operator(self.cfg.operator_phone)
        self.detector_factory = detector_factory or Detector
        self.bus = EventBus()
        self.locs = LocationService()
        self.alerts = AlertService(self.db, self.cfg, live_provider=live_provider)
        self.alerts.bus = self.bus
        self.events = EventService(self.db, self.cfg, self.alerts, self.bus)
        self.session = DetectionSession(self.db, self.cfg, self.events, self.locs, self.bus, self.detector_factory, source_factory)
        self.jobs = VideoJobs(self.db, self.cfg, self.events, self.locs, self.detector_factory)
        self._img_det, self._img_lock = None, threading.Lock()

    def image_detector(self):
        with self._img_lock:
            if self._img_det is None:
                self._img_det = self.detector_factory(self.cfg.model_path)
            return self._img_det
