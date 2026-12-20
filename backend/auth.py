"""Authentication, password hashing, signed tokens, and RBAC dependencies.

Uses Python stdlib hashlib.pbkdf2_hmac (SHA-256, 200,000 iterations, salted)
and itsdangerous URLSafeTimedSerializer to stay zero-C-extension across OSes.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Optional

from fastapi import Depends, HTTPException, Request, Response, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import settings
from backend.db import get_db
from backend.models import Facility, User

PBKDF2_ITERATIONS = 200_000
PBKDF2_ALGO = "sha256"
TOKEN_SALT = "roadsos-auth-v1"


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(PBKDF2_ALGO, password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_{PBKDF2_ALGO}${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, iter_str, salt_hex, digest_hex = stored_hash.split("$", 3)
        if scheme != f"pbkdf2_{PBKDF2_ALGO}":
            return False
        iterations = int(iter_str)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except (ValueError, TypeError):
        return False
    actual = hashlib.pbkdf2_hmac(PBKDF2_ALGO, password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(actual, expected)


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.secret_key, salt=TOKEN_SALT)


def create_access_token(user_id: int, role: str) -> str:
    return _serializer().dumps({"uid": int(user_id), "role": role})


def decode_access_token(token: str) -> Optional[dict]:
    try:
        payload = _serializer().loads(token, max_age=settings.token_ttl_seconds)
    except (BadSignature, SignatureExpired, ValueError):
        return None
    if not isinstance(payload, dict) or "uid" not in payload or "role" not in payload:
        return None
    return payload


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=settings.token_ttl_seconds,
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=settings.session_cookie_name, path="/")


def extract_token(request: Request) -> Optional[str]:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        candidate = auth_header[7:].strip()
        if candidate:
            return candidate
    cookie_tok = request.cookies.get(settings.session_cookie_name)
    if cookie_tok:
        return cookie_tok.strip()
    return None


def _resolve_user(request: Request, db: Session) -> Optional[User]:
    token = extract_token(request)
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload:
        return None
    user = db.scalar(select(User).where(User.id == int(payload["uid"])))
    if user is None or not user.is_active:
        return None
    if user.role != payload.get("role"):
        return None
    return user


def get_optional_user(request: Request, db: Session = Depends(get_db)) -> Optional[User]:
    """Never fails on public emergency routes; returns None for guests."""
    return _resolve_user(request, db)


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user = _resolve_user(request, db)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required or session expired.",
        )
    return user


def require_citizen(user: User = Depends(get_current_user)) -> User:
    if user.role != "citizen":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Citizen role required.",
        )
    return user


def require_facility_user(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> tuple[User, Facility]:
    if user.role != "facility" or user.facility_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Facility desk account required.",
        )
    facility = db.scalar(select(Facility).where(Facility.id == user.facility_id))
    if facility is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Linked facility record not found.",
        )
    return user, facility


def require_verified_facility(
    pair: tuple[User, Facility] = Depends(require_facility_user),
) -> tuple[User, Facility]:
    """Blocks pending/rejected/revoked facilities from viewing any patient alerts.

    Facilities in 'reverify' remain allowed at their previously approved trauma_tier
    so an active ER is never suddenly blinded during an upgrade review.
    """
    user, facility = pair
    if facility.verification_status not in ("verified", "reverify"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Facility status is '{facility.verification_status}'. SuperAdmin approval is required before accessing alerts.",
        )
    return user, facility


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="SuperAdmin role required.",
        )
    return user
