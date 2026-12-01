"""Location resolution for detections.

Location *types* are always explicit so a camera/operator position is never presented as the
exact position of a detected person:
  camera_location | drone_location | estimated_person | simulated | unavailable
"""
import math
import random
import threading
import time
from abc import ABC, abstractmethod
from datetime import datetime

from .utils import now_iso, valid_coords

TYPE_LABELS = {
    "camera_location": "Camera location",
    "drone_location": "Drone location",
    "estimated_person": "Estimated person location",
    "simulated": "Simulated location (demo only)",
    "unavailable": "Location unavailable",
}
DEVICE_SOURCES = {"browser", "mobile", "external_gps"}


def unavailable(reason="No location source available") -> dict:
    return {"latitude": None, "longitude": None, "accuracy": None, "source": "none",
            "location_type": "unavailable", "timestamp": None, "note": reason}


# --------------------------------------------------------------------------- target geolocation
class TargetGeolocator(ABC):
    """Interface for converting a detected pixel into ground coordinates."""

    @abstractmethod
    def estimate(self, telemetry: dict, bbox, frame_size, settings: dict):
        """Return (lat, lon) or None when inputs are insufficient."""


def project_to_ground(lat, lon, alt_agl_m, yaw_deg, pitch_down_deg, hfov_deg, u, v, width, height):
    """Pinhole-camera ray / flat-ground intersection.

    yaw_deg: heading of camera, degrees clockwise from true north.
    pitch_down_deg: camera tilt below the horizon (90 = nadir). Roll is assumed 0.
    Returns (lat, lon) or None if the ray does not reach the ground within 2 km.
    """
    if alt_agl_m is None or alt_agl_m <= 0 or hfov_deg is None:
        return None
    fx = (width / 2) / math.tan(math.radians(hfov_deg) / 2)  # square pixels assumed
    xt, yt = (u - width / 2) / fx, (v - height / 2) / fx
    p = math.radians(pitch_down_deg)
    ray_h = math.cos(p) - yt * math.sin(p)       # along heading
    ray_r = xt                                    # to the right
    ray_u = -math.sin(p) - yt * math.cos(p)       # up (must be negative to hit ground)
    if ray_u >= -1e-3:
        return None
    t = alt_agl_m / -ray_u
    fwd, right = t * ray_h, t * ray_r
    if math.hypot(fwd, right) > 2000:
        return None
    yaw = math.radians(yaw_deg)
    north = fwd * math.cos(yaw) - right * math.sin(yaw)
    east = fwd * math.sin(yaw) + right * math.cos(yaw)
    dlat = north / 111_320.0
    dlon = east / (111_320.0 * math.cos(math.radians(lat)))
    return lat + dlat, lon + dlon


class FlatTerrainGeolocator(TargetGeolocator):
    """Geometric estimate assuming locally flat terrain. Requires synchronized telemetry
    (lat, lon, altitude above ground, yaw, camera pitch) and the camera's horizontal field of view.
    No lens-distortion model or DEM is applied, so results are ESTIMATES with unquantified error."""

    def estimate(self, telemetry, bbox, frame_size, settings):
        t = telemetry or {}
        need = ("latitude", "longitude", "yaw_deg", "pitch_down_deg")
        if any(t.get(k) is None for k in need) or not frame_size or not bbox:
            return None
        hfov = t.get("hfov_deg") or settings.get("camera_hfov_deg")
        agl = t.get("altitude_agl_m")
        if agl is None and t.get("altitude_amsl_m") is not None:
            agl = t["altitude_amsl_m"] - float(settings.get("ground_elevation_m") or 0.0)
        u, v = (bbox[0] + bbox[2]) / 2, bbox[3]  # feet of the person = bottom-centre of the box
        return project_to_ground(t["latitude"], t["longitude"], agl, t["yaw_deg"], t["pitch_down_deg"],
                                 hfov, u, v, frame_size[0], frame_size[1])


# --------------------------------------------------------------------------- service
class LocationService:
    def __init__(self, geolocator: TargetGeolocator = None):
        self.geolocator = geolocator or FlatTerrainGeolocator()
        self._lock = threading.Lock()
        self._device = None       # latest browser / mobile / external GPS fix
        self._telemetry = None    # latest live drone telemetry
        self.client_state = "unknown"  # granted | denied | unavailable | unknown

    # -- inputs
    def update_device(self, lat, lon, accuracy=None, source="browser", altitude=None, heading=None):
        if not valid_coords(lat, lon):
            raise ValueError("Invalid coordinates")
        if source not in DEVICE_SOURCES:
            raise ValueError(f"source must be one of {sorted(DEVICE_SOURCES)}")
        with self._lock:
            self._device = {"latitude": float(lat), "longitude": float(lon), "accuracy": accuracy, "altitude": altitude,
                            "source": source, "location_type": "camera_location", "timestamp": now_iso(), "_mono": time.monotonic()}
            self.client_state = "granted"

    def update_telemetry(self, t: dict):
        if not valid_coords(t.get("latitude"), t.get("longitude")):
            raise ValueError("Invalid coordinates")
        with self._lock:
            self._telemetry = {**t, "timestamp": now_iso(), "_mono": time.monotonic()}

    def set_client_state(self, state):
        self.client_state = state

    # -- queries
    def _fresh(self, rec, max_age):
        return rec is not None and time.monotonic() - rec["_mono"] <= max_age

    @staticmethod
    def simulated(settings):
        """Clearly labelled fake coordinates. NEVER produced in live mode."""
        if settings.get("mode") == "live" or not settings.get("use_simulated_gps"):
            return None
        b_lat, b_lon = float(settings["simulated_base_latitude"]), float(settings["simulated_base_longitude"])
        return {"latitude": b_lat + random.uniform(-0.0006, 0.0006), "longitude": b_lon + random.uniform(-0.0006, 0.0006),
                "accuracy": None, "source": "simulated", "location_type": "simulated", "timestamp": now_iso(),
                "note": "SIMULATED coordinates for demonstration only"}

    def for_upload(self, settings, exif=None):
        """Uploaded media never inherits the operator's live position: EXIF/telemetry, else simulated (demo) / unavailable."""
        return exif or self.simulated(settings) or unavailable("No GPS metadata in uploaded file")

    def current(self, settings) -> dict:
        """Best currently available location, without any detection."""
        return self.resolve(settings)

    def resolve(self, settings, telemetry=None, bbox=None, frame_size=None, allow_simulated=True) -> dict:
        live = settings.get("mode") == "live"
        max_age = float(settings.get("gps_max_age_seconds", 60))
        telemetry = telemetry or (self._telemetry if self._fresh(self._telemetry, 5) else None)

        if telemetry:
            est = self.geolocator.estimate(telemetry, bbox, frame_size, settings) if bbox else None
            if est and valid_coords(*est):
                return {"latitude": est[0], "longitude": est[1], "accuracy": None, "source": "drone_telemetry+flat_terrain_estimate",
                        "location_type": "estimated_person", "timestamp": telemetry.get("timestamp") or now_iso(),
                        "note": "Geometric estimate; accuracy not quantified"}
            return {"latitude": float(telemetry["latitude"]), "longitude": float(telemetry["longitude"]), "accuracy": telemetry.get("accuracy"),
                    "source": "drone_telemetry", "location_type": "drone_location",
                    "timestamp": telemetry.get("timestamp") or now_iso(), "note": "Position of the drone, not of the person"}

        with self._lock:
            dev = dict(self._device) if self._fresh(self._device, max_age) else None
        if dev:
            dev.pop("_mono", None)
            dev["note"] = "Position of the camera/operator device, not of the person"
            return dev

        if valid_coords(settings.get("manual_latitude"), settings.get("manual_longitude")):
            return {"latitude": float(settings["manual_latitude"]), "longitude": float(settings["manual_longitude"]), "accuracy": None,
                    "source": "manual", "location_type": "camera_location", "timestamp": now_iso(),
                    "note": "Manually configured search-area / camera position"}

        if allow_simulated:
            sim = self.simulated(settings)
            if sim:
                return sim
        return unavailable("GPS permission denied" if self.client_state == "denied" else "No location source available")


# --------------------------------------------------------------------------- upload helpers
def exif_gps(path):
    """GPS metadata embedded in an uploaded photo, or None."""
    try:
        from PIL import Image
        with Image.open(path) as im:
            gps = im.getexif().get_ifd(0x8825)
    except Exception:
        return None
    if not gps or 2 not in gps or 4 not in gps:
        return None
    try:
        def deg(v):
            d, m, s = (float(x) for x in v)
            return d + m / 60 + s / 3600
        lat, lon = deg(gps[2]), deg(gps[4])
        lat = -lat if gps.get(1, "N") == "S" else lat
        lon = -lon if gps.get(3, "E") == "W" else lon
    except Exception:
        return None
    if not valid_coords(lat, lon) or (lat == 0 and lon == 0):
        return None
    return {"latitude": lat, "longitude": lon, "accuracy": None, "source": "image_exif", "location_type": "camera_location",
            "timestamp": now_iso(), "note": "Photo GPS metadata = where the camera was, not the person"}


def telemetry_at(track: list, t_sec: float, tolerance=2.0):
    """Nearest telemetry sample for an uploaded video timestamp (seconds); None if too far away."""
    if not track:
        return None
    best = min(track, key=lambda s: abs(float(s.get("t", 0)) - t_sec))
    return best if abs(float(best.get("t", 0)) - t_sec) <= tolerance else None


# --------------------------------------------------------------------------- reverse geocoding
class ReverseGeocoder:
    """OpenStreetMap Nominatim (usage policy: <=1 req/s, identify the app). Failure returns None."""

    def __init__(self):
        self._cache, self._last, self._lock = {}, 0.0, threading.Lock()

    def lookup(self, lat, lon, user_agent):
        key = (round(lat, 5), round(lon, 5))
        if key in self._cache:
            return self._cache[key]
        try:
            import requests
            with self._lock:
                wait = 1.1 - (time.monotonic() - self._last)
                if wait > 0:
                    time.sleep(wait)
                self._last = time.monotonic()
            r = requests.get("https://nominatim.openstreetmap.org/reverse",
                             params={"format": "jsonv2", "lat": lat, "lon": lon, "zoom": 18},
                             headers={"User-Agent": user_agent}, timeout=6)
            name = r.json().get("display_name") if r.ok else None
        except Exception:
            return None  # offline: not cached so it can be retried later
        self._cache[key] = name
        return name


# --------------------------------------------------------------------------- external NMEA GPS
def parse_gga(sentence: str):
    """Parse $xxGGA -> dict(lat, lon, accuracy, altitude) or None if there is no fix."""
    try:
        f = sentence.strip().split("*")[0].split(",")
        if not f[0].endswith("GGA") or int(f[6] or 0) == 0:
            return None
        def conv(v, hemi, deg_digits):
            d = float(v[:deg_digits]) + float(v[deg_digits:]) / 60
            return -d if hemi in ("S", "W") else d
        lat, lon = conv(f[2], f[3], 2), conv(f[4], f[5], 3)
        hdop = float(f[8]) if f[8] else None
        return {"latitude": lat, "longitude": lon, "accuracy": hdop * 5 if hdop else None,  # rough HDOP x 5 m
                "altitude": float(f[9]) if f[9] else None}
    except (IndexError, ValueError):
        return None


class SerialGpsReader(threading.Thread):
    def __init__(self, port, baud, service: LocationService):
        super().__init__(daemon=True)
        self.port, self.baud, self.service, self.stop_flag = port, baud, service, False

    def run(self):
        try:
            import serial
        except ImportError:
            return
        while not self.stop_flag:
            try:
                with serial.Serial(self.port, self.baud, timeout=2) as s:
                    while not self.stop_flag:
                        line = s.readline().decode("ascii", "ignore")
                        fix = parse_gga(line) if "GGA" in line else None
                        if fix:
                            self.service.update_device(fix["latitude"], fix["longitude"], fix["accuracy"], "external_gps", fix["altitude"])
            except Exception:
                time.sleep(5)
