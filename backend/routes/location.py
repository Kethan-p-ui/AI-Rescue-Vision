from fastapi import APIRouter, Depends, HTTPException

from ..deps import current_user, get_state
from ..models import ClientGpsState, LocationIn, TelemetryIn
from ..gps_service import TYPE_LABELS

router = APIRouter(prefix="/api", tags=["location"])


@router.post("/location")
def push_location(body: LocationIn, state=Depends(get_state), _=Depends(current_user)):
    """Browser / mobile / external GPS fix. It is the CAMERA/OPERATOR position, never the person's."""
    state.locs.update_device(body.latitude, body.longitude, body.accuracy, body.source, body.altitude, body.heading)
    return {"ok": True}


@router.post("/location/status")
def client_state(body: ClientGpsState, state=Depends(get_state), _=Depends(current_user)):
    state.locs.set_client_state(body.state)
    return {"ok": True}


@router.post("/telemetry")
def push_telemetry(body: TelemetryIn, state=Depends(get_state), _=Depends(current_user)):
    """Live drone telemetry. Position-only telemetry yields 'Drone location'; with yaw, pitch, altitude and
    camera FOV the flat-terrain estimator yields 'Estimated person location'."""
    state.locs.update_telemetry(body.model_dump())
    return {"ok": True}


@router.get("/location/current")
def current(state=Depends(get_state), _=Depends(current_user)):
    s = state.db.all_settings()
    loc = state.locs.current(s)
    loc.pop("_mono", None)
    return {**loc, "label": TYPE_LABELS[loc["location_type"]], "client_state": state.locs.client_state, "mode": s["mode"]}
