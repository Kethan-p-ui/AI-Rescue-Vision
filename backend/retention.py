"""Delete detection data (and image folders) older than the configured retention period."""
import shutil
from datetime import datetime, timedelta


def purge_old(db, cfg) -> int:
    days = int(db.all_settings().get("retention_days") or 0)
    if days <= 0:
        return 0
    cutoff = (datetime.now().astimezone() - timedelta(days=days)).isoformat(timespec="seconds")
    old = db.query("SELECT id, detection_id FROM detection_events WHERE detected_at < ?", (cutoff,))
    for ev in old:
        shutil.rmtree(cfg.storage_dir / "detections" / ev["detection_id"], ignore_errors=True)
        db.execute("DELETE FROM detection_events WHERE id=?", (ev["id"],))
    return len(old)
