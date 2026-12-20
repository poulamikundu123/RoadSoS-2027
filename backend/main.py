"""RoadSoS FastAPI entrypoint (zero-config SQLite + optional SPA static hosting)."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from backend.config import FRONTEND_DIST_DIR, settings
from backend.db import init_db
from backend.routers import admin, auth, citizen, facility, public

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    if settings.using_ephemeral_secret:
        logger.warning(
            "SECRET_KEY is not set; using an ephemeral dev signing key for this process. "
            "Set SECRET_KEY in backend/.env for persistent sessions or APP_ENV=production."
        )
    logger.info(
        "%s v%s started (env=%s, osrm=%s, twilio=%s)",
        settings.app_name,
        settings.app_version,
        settings.app_env,
        settings.enable_osrm,
        settings.twilio_enabled,
    )
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Offline-first 3-role Golden-Hour crash-to-trauma coordination API "
        "(Theme 03: Emergency Care that Saves Crash Victims)."
    ),
    lifespan=lifespan,
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response


app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(HTTPException)
async def http_exception_envelope(_request: Request, exc: HTTPException) -> JSONResponse:
    if isinstance(exc.detail, dict):
        body = {"success": False, **exc.detail}
    else:
        body = {"success": False, "error": str(exc.detail), "status_code": exc.status_code}
    return JSONResponse(status_code=exc.status_code, content=body, headers=exc.headers)


# Mount API routers
app.include_router(auth.router)
app.include_router(public.router)
app.include_router(citizen.router)
app.include_router(facility.router)
app.include_router(admin.router)

# Serve built React SPA automatically once frontend/dist exists
_DIST_ASSETS = FRONTEND_DIST_DIR / "assets"
if _DIST_ASSETS.is_dir():
    app.mount("/assets", StaticFiles(directory=str(_DIST_ASSETS)), name="assets")


@app.get("/", include_in_schema=False)
def root():
    index_file = FRONTEND_DIST_DIR / "index.html"
    if index_file.is_file():
        return FileResponse(str(index_file))
    return {
        "app": settings.app_name,
        "version": settings.app_version,
        "status": "backend_ready",
        "docs": "/docs",
        "health": "/api/health",
        "note": "Frontend bundle not built yet. Drop design.md to build /frontend.",
    }


@app.get("/{spa_path:path}", include_in_schema=False)
def spa_fallback(spa_path: str):
    if spa_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API endpoint not found.")
    candidate = (FRONTEND_DIST_DIR / spa_path).resolve()
    try:
        candidate.relative_to(FRONTEND_DIST_DIR.resolve())
        if candidate.is_file():
            return FileResponse(str(candidate))
    except ValueError:
        pass
    index_file = FRONTEND_DIST_DIR / "index.html"
    if index_file.is_file():
        return FileResponse(str(index_file))
    raise HTTPException(status_code=404, detail="Frontend not built yet. See /docs for API.")
