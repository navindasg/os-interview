"""FastAPI app factory: REST routes + interview WebSocket + static client.

Reuses osvoice's WebSocket transport verbatim, supplying a session-aware pipeline
factory. The static client is mounted at ``/`` LAST so it never shadows the API
or the ``/ws`` endpoint. Providers and the heavy model load once in the lifespan.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

logger = logging.getLogger("osint.server.app")

# os-int/clients/web (app.py is at osint/server/app.py).
_WEB_DIR = Path(__file__).resolve().parent.parent.parent / "clients" / "web"


def build_server(metrics: bool = False):
    """Construct the os-int FastAPI application."""
    from fastapi import FastAPI, WebSocket

    from osvoice.transport_ws import websocket_endpoint

    from osint.server.deps import Runtime
    from osint.server.routes import router
    from osint.server.ws import interview_pipeline_factory

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        runtime = Runtime()
        await runtime.load()
        app.state.runtime = runtime
        logger.info("os-int ready (live=%s, heavy=%s)", runtime.lm_live, runtime.heavy)
        try:
            yield
        finally:
            await runtime.close()

    app = FastAPI(title="os-int", lifespan=lifespan)
    app.state.metrics = metrics

    app.include_router(router)

    @app.websocket("/ws")
    async def ws(websocket: WebSocket) -> None:
        session_id = websocket.query_params.get("session")
        session = app.state.runtime.sessions.get(session_id)
        if session is None:
            await websocket.accept()
            await websocket.close(code=4404)  # policy violation: unknown session
            return
        await websocket_endpoint(websocket, interview_pipeline_factory(app))

    _mount_static(app)
    return app


def _mount_static(app) -> None:
    if not _WEB_DIR.is_dir():
        logger.warning("no web client at %s; static UI disabled", _WEB_DIR)
        return
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=str(_WEB_DIR), html=True), name="web")
    logger.info("serving web client from %s", _WEB_DIR)
