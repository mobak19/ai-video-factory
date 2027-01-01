"""FastAPI application entry point."""

from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router as api_v1_router
from app.core.config import get_settings
from app.core.logging import correlation_id_var, setup_logging
from app.database.session import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    setup_logging(settings.LOG_LEVEL, service_name="backend")
    await init_db()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Autonomous AI YouTube Video Factory",
        version="1.0.0",
        description="Fault-tolerant autonomous YouTube Shorts production backend & orchestrator.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        token = correlation_id_var.set(req_id)
        start = time.perf_counter()
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            response.headers["X-Process-Time-Ms"] = f"{(time.perf_counter() - start) * 1000:.2f}"
            return response
        finally:
            correlation_id_var.reset(token)

    app.include_router(api_v1_router)

    # Serve zero-build fallback dashboard if built dist is not present
    dashboard_dist = Path(__file__).resolve().parents[2] / "dashboard" / "dist"
    dashboard_fallback = Path(__file__).resolve().parents[2] / "dashboard" / "fallback.html"

    if dashboard_dist.exists():
        app.mount("/", StaticFiles(directory=str(dashboard_dist), html=True), name="dashboard")
    elif dashboard_fallback.exists():
        @app.get("/", response_class=HTMLResponse, include_in_schema=False)
        async def serve_fallback_dashboard():
            return dashboard_fallback.read_text(encoding="utf-8")

    return app


app = create_app()
