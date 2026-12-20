"""Lightweight abuse protection for emergency endpoints (NO CAPTCHA on SOS!).

Provides:
- Thread-safe in-memory sliding-window rate limiter
- Privacy-preserving SHA-256 guest client fingerprint (no raw IP stored)
- 120s duplicate incident detection & 60s cooldown check
"""

from __future__ import annotations

import hashlib
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import settings
from backend.models import Incident, User


class SlidingWindowLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, max_requests: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            dq = self._buckets[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please wait briefly and try again.",
                    headers={"Retry-After": str(window_seconds)},
                )
            dq.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowLimiter()


def hash_client_key(request: Request) -> str:
    ip = request.client.host if request.client else "unknown"
    forwarded = request.headers.get("X-Client-Key", "")
    raw = f"{ip}|{forwarded}|{settings.secret_key[:12]}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def check_sos_duplicate_or_cooldown(
    db: Session,
    *,
    reporter_user: Optional[User],
    client_key: str,
    lat: float,
    lng: float,
    severity: str,
) -> tuple[Optional[Incident], Optional[str]]:
    """Return (duplicate_incident, cooldown_error_message).

    Never blocks with a CAPTCHA.
    """
    query = select(Incident).order_by(Incident.created_at.desc()).limit(1)
    if reporter_user is not None:
        query = query.where(Incident.reporter_user_id == reporter_user.id)
    else:
        query = query.where(Incident.reporter_client_key == client_key)

    latest = db.scalar(query)
    if latest is None:
        return None, None

    latest_ts = latest.created_at
    if latest_ts.tzinfo is None:
        latest_ts = latest_ts.replace(tzinfo=timezone.utc)
    age_s = (datetime.now(timezone.utc) - latest_ts).total_seconds()

    same_spot = round(latest.lat, 4) == round(lat, 4) and round(latest.lng, 4) == round(lng, 4)
    if (
        same_spot
        and latest.severity == severity
        and age_s <= settings.sos_duplicate_window_seconds
        and latest.status not in ("resolved", "false_alarm")
    ):
        return latest, None

    if 0 <= age_s < settings.sos_cooldown_seconds:
        wait_s = max(1, int(settings.sos_cooldown_seconds - age_s))
        return None, f"Recent SOS already logged. Please wait {wait_s}s before sending another alert, or call 108/112."

    return None, None
