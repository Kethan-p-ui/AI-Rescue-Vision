"""FastAPI entry point:  uvicorn backend.main:create_app --factory --port 8000"""
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .gps_service import SerialGpsReader
from .retention import purge_old
from .routes import admin, auth, data, detection, location, system
from .security import verify_token
from .state import AppState


def create_app(state: AppState = None) -> FastAPI:
    state = state or AppState()

    @asynccontextmanager
    async def lifespan(app):
        state.bus.loop = asyncio.get_running_loop()
        state.alerts.start()
        purge_old(state.db, state.cfg)
        if state.cfg.gps_serial_port:
            SerialGpsReader(state.cfg.gps_serial_port, state.cfg.gps_serial_baud, state.locs).start()
        yield
        state.session.stop()
        state.alerts.stop()

    app = FastAPI(title="AI Rescue Vision API", version="1.0", lifespan=lifespan,
                  description="Real-time human detection for search and rescue. Academic prototype - all detections need human verification.")
    app.state.rescue = state
    app.add_middleware(
        CORSMiddleware,
        allow_origins=state.cfg.cors_origins,
        allow_origin_regex=state.cfg.cors_origin_regex or None,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for r in (auth, detection, data, location, admin, system):
        app.include_router(r.router)

    @app.websocket("/ws")
    async def ws(websocket: WebSocket, token: str = ""):
        if not verify_token(state.cfg.secret_key, token):
            await websocket.close(code=4401)
            return
        await websocket.accept()
        q = state.bus.subscribe()
        try:
            while True:
                await websocket.send_json(await q.get())
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            state.bus.unsubscribe(q)

    dist = state.cfg.root / "frontend" / "dist"
    if (dist / "index.html").is_file():  # single-process deployment: serve the built React app (SPA fallback)
        if (dist / "assets").is_dir():
            app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            if path.startswith(("api", "ws")):
                raise HTTPException(404)
            f = (dist / path).resolve()
            if path and f.is_file() and dist.resolve() in f.parents:
                return FileResponse(f)
            return FileResponse(dist / "index.html")
    return app
