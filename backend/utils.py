"""Small pure helpers shared by several modules."""
import re
from datetime import datetime

E164 = re.compile(r"^\+[1-9]\d{7,14}$")


def validate_e164(phone: str) -> bool:
    return bool(phone and E164.match(phone))


def mask_phone(phone: str) -> str:
    """+917416021172 -> +91*******72 (used in public views, logs and exports)."""
    if not phone or len(phone) < 7:
        return "***"
    return phone[:3] + "*" * (len(phone) - 5) + phone[-2:]


def now_iso() -> str:
    """Local time with UTC offset, e.g. 2026-12-01T14:03:22+05:30."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def maps_link(lat, lon):
    if lat is None or lon is None:
        return None
    return f"https://www.google.com/maps?q={lat:.6f},{lon:.6f}"


def directions_link(lat, lon):
    if lat is None or lon is None:
        return None
    return f"https://www.google.com/maps/dir/?api=1&destination={lat:.6f},{lon:.6f}"


def valid_coords(lat, lon) -> bool:
    try:
        return lat is not None and lon is not None and -90 <= float(lat) <= 90 and -180 <= float(lon) <= 180
    except (TypeError, ValueError):
        return False


def iou(a, b) -> float:
    ix1, iy1, ix2, iy2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0
