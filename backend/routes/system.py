import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from ..deps import current_user, get_state
from ..detector import inspect_model

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health(state=Depends(get_state)):
    s = state.db.all_settings()
    try:
        state.db.one("SELECT 1 x")
        db_ok = True
    except Exception:
        db_ok = False
    model = inspect_model(state.cfg.model_path) if state.detector_factory.__name__ == "Detector" else {"status": "ready", "model": "test"}
    return {"status": "ok" if db_ok else "degraded", "database": "ok" if db_ok else "error", "model": model, "mode": s["mode"],
            "detection_state": state.session.stats["state"], "live": state.alerts.live_status(s),
            "ai_analysis": {"configured": bool(state.cfg.xai_api_key), "model": state.cfg.xai_model},
            "default_admin_password": state.cfg.admin_password == "admin123"}


@router.get("/performance")
def performance(state=Depends(get_state), _=Depends(current_user)):
    """Measured values only. Evaluation metrics exist only after training/evaluate.py has been run."""
    f = state.cfg.storage_dir / "metrics.json"
    evaluation = json.loads(f.read_text()) if f.is_file() else None
    st = state.session.stats
    return {"model": inspect_model(state.cfg.model_path), "evaluation": evaluation,
            "runtime": {"fps": st["fps"] if st["frames"] else None, "inference_ms": st["inference_ms"] if st["frames"] else None,
                        "device": st.get("device")},
            "confusion_matrix_url": "/api/performance/confusion-matrix" if (state.cfg.storage_dir / "confusion_matrix.png").is_file() else None}


@router.get("/performance/confusion-matrix")
def confusion(state=Depends(get_state), _=Depends(current_user)):
    p = state.cfg.storage_dir / "confusion_matrix.png"
    if not p.is_file():
        raise HTTPException(404, "Not evaluated")
    return FileResponse(p, media_type="image/png")
