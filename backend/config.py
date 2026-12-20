"""Centralized, path-anchored configuration for the RoadSoS backend.

All filesystem paths are resolved relative to this file so the server and
tests behave identically regardless of the caller's current working directory.
Zero environment variables are required for local development/PoC startup.
"""

from __future__ import annotations

import logging
import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent
DATA_DIR = BACKEND_DIR / "data"
FRONTEND_DIST_DIR = PROJECT_ROOT / "frontend" / "dist"


def _load_dotenv_minimal(env_path: Path) -> None:
    """Load simple KEY=VALUE pairs from .env without requiring python-dotenv."""
    if not env_path.is_file():
        return
    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    except OSError as exc:
        logger.warning("Could not read %s: %s", env_path, exc)


_load_dotenv_minimal(BACKEND_DIR / ".env")


def _parse_bool(raw: str | None, default: bool = False) -> bool:
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _parse_csv(raw: str | None, default: List[str]) -> List[str]:
    if not raw:
        return list(default)
    items = [part.strip() for part in raw.split(",") if part.strip()]
    return items or list(default)


def _resolve_secret_key(app_env: str) -> tuple[str, bool]:
    env_key = os.getenv("SECRET_KEY", "").strip()
    if env_key and env_key != "dev-secret-change-in-prod":
        return env_key, False
    if app_env == "production":
        raise RuntimeError(
            "SECRET_KEY must be set to a strong random value when APP_ENV=production."
        )
    # Ephemeral per-process fallback for zero-config local PoC runs.
    # (Persisted across nothing; avoids committing any hard-coded secret.)
    return secrets.token_urlsafe(48), True


def _resolve_database_url() -> str:
    explicit = os.getenv("DATABASE_URL", "").strip()
    if explicit:
        return explicit
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    db_file = (DATA_DIR / "roadsos.db").resolve()
    return f"sqlite:///{db_file.as_posix()}"


@dataclass(frozen=True)
class Settings:
    app_name: str = "RoadSoS API"
    app_version: str = "2.0.0"
    app_env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development").strip().lower())
    secret_key: str = ""
    using_ephemeral_secret: bool = False
    database_url: str = field(default_factory=_resolve_database_url)
    token_ttl_seconds: int = field(default_factory=lambda: int(os.getenv("TOKEN_TTL_SECONDS", "86400")))
    session_cookie_name: str = "roadsos_session"
    session_cookie_secure: bool = field(default_factory=lambda: _parse_bool(os.getenv("SESSION_COOKIE_SECURE"), False))
    cors_origins: List[str] = field(
        default_factory=lambda: _parse_csv(
            os.getenv("CORS_ORIGINS"),
            [
                "http://localhost:5173",
                "http://127.0.0.1:5173",
                "http://localhost:8000",
                "http://127.0.0.1:8000",
            ],
        )
    )
    enable_osrm: bool = field(default_factory=lambda: _parse_bool(os.getenv("ENABLE_OSRM"), False))
    osrm_base_url: str = field(default_factory=lambda: os.getenv("OSRM_BASE_URL", "https://router.project-osrm.org").rstrip("/"))
    osrm_timeout_seconds: float = field(default_factory=lambda: float(os.getenv("OSRM_TIMEOUT_SECONDS", "4.0")))
    sos_duplicate_window_seconds: int = field(default_factory=lambda: int(os.getenv("SOS_DUPLICATE_WINDOW_SECONDS", "120")))
    sos_cooldown_seconds: int = field(default_factory=lambda: int(os.getenv("SOS_COOLDOWN_SECONDS", "60")))
    default_service_radius_km: float = field(default_factory=lambda: float(os.getenv("DEFAULT_SERVICE_RADIUS_KM", "25.0")))
    min_service_radius_km: float = 5.0
    max_service_radius_km: float = 50.0
    twilio_sid: str = field(default_factory=lambda: os.getenv("TWILIO_SID", "").strip())
    twilio_token: str = field(default_factory=lambda: os.getenv("TWILIO_TOKEN", "").strip())
    twilio_phone: str = field(default_factory=lambda: os.getenv("TWILIO_PHONE", "").strip())
    nvidia_nim_api_key: str = field(default_factory=lambda: os.getenv("NVIDIA_NIM_API_KEY", "").strip())

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def twilio_enabled(self) -> bool:
        return bool(self.twilio_sid and self.twilio_token and self.twilio_phone)

    @property
    def llm_enabled(self) -> bool:
        return bool(self.nvidia_nim_api_key)


def load_settings() -> Settings:
    app_env = os.getenv("APP_ENV", "development").strip().lower()
    if app_env not in {"development", "testing", "production"}:
        app_env = "development"
    secret_key, ephemeral = _resolve_secret_key(app_env)
    return Settings(
        app_env=app_env,
        secret_key=secret_key,
        using_ephemeral_secret=ephemeral,
    )


settings = load_settings()
