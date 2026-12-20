"""Authentication & onboarding routes for citizen, facility, and admin roles.

Note: There is intentionally NO public admin registration endpoint.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.auth import (
    clear_session_cookie,
    create_access_token,
    get_current_user,
    hash_password,
    set_session_cookie,
    verify_password,
)
from backend.config import settings
from backend.db import get_db
from backend.models import CitizenProfile, Facility, User, utcnow
from backend.schemas import (
    AuthResponseOut,
    CitizenRegisterIn,
    FacilityRegisterIn,
    LoginIn,
    UserOut,
)
from backend.services.abuse import rate_limiter
from backend.services.serializers import serialize_user, write_audit_log

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register-citizen", response_model=AuthResponseOut, status_code=status.HTTP_201_CREATED)
def register_citizen(
    payload: CitizenRegisterIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponseOut:
    ip = request.client.host if request.client else "unknown"
    rate_limiter.check(f"reg_cit:{ip}", max_requests=10, window_seconds=60)

    if db.scalar(select(User).where(User.email == payload.email)):
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        role="citizen",
        full_name=payload.full_name.strip(),
        phone=payload.phone,
    )
    db.add(user)
    db.flush()
    db.add(CitizenProfile(user_id=user.id, updated_at=utcnow()))
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.role)
    set_session_cookie(response, token)
    return AuthResponseOut(access_token=token, user=serialize_user(user))


@router.post("/register-facility", response_model=AuthResponseOut, status_code=status.HTTP_201_CREATED)
def register_facility(
    payload: FacilityRegisterIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponseOut:
    """Self-register a Hospital / Trauma Center / Blood Bank.

    Always starts in verification_status='pending' — cannot view any patient
    alerts until explicitly approved by SuperAdmin.
    """
    ip = request.client.host if request.client else "unknown"
    rate_limiter.check(f"reg_fac:{ip}", max_requests=10, window_seconds=60)

    if db.scalar(select(User).where(User.email == payload.email)):
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    facility = Facility(
        name=payload.facility_name.strip(),
        facility_type=payload.facility_type,
        trauma_tier="none" if payload.facility_type == "blood_bank" else payload.trauma_tier,
        has_24x7_er=bool(payload.has_24x7_er) if payload.facility_type != "blood_bank" else False,
        has_ct_scan=bool(payload.has_ct_scan) if payload.facility_type != "blood_bank" else False,
        has_blood_bank=True if payload.facility_type == "blood_bank" else bool(payload.has_blood_bank),
        is_accepting=True,
        service_radius_km=payload.service_radius_km,
        lat=payload.lat,
        lng=payload.lng,
        phone=payload.facility_phone,
        address=payload.address.strip(),
        verification_status="pending",
        data_source="self_registered",
    )
    db.add(facility)
    db.flush()

    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        role="facility",
        full_name=payload.contact_name.strip(),
        phone=payload.contact_phone,
        facility_id=facility.id,
    )
    db.add(user)
    db.flush()

    write_audit_log(
        db,
        actor=user,
        action="facility_registered_pending",
        target_type="facility",
        target_id=facility.id,
        reason="Self-registration awaiting SuperAdmin verification",
        payload={"facility_name": facility.name, "trauma_tier_claimed": facility.trauma_tier},
    )
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.role)
    set_session_cookie(response, token)
    return AuthResponseOut(access_token=token, user=serialize_user(user))


@router.post("/login", response_model=AuthResponseOut)
def login(
    payload: LoginIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponseOut:
    ip = request.client.host if request.client else "unknown"
    rate_limiter.check(f"login:{ip}", max_requests=25, window_seconds=60)

    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="This account has been deactivated.")

    token = create_access_token(user.id, user.role)
    set_session_cookie(response, token)
    return AuthResponseOut(access_token=token, user=serialize_user(user))


@router.post("/logout")
def logout(response: Response) -> dict:
    clear_session_cookie(response)
    return {"success": True}


@router.get("/me", response_model=UserOut)
def get_me(user: User = Depends(get_current_user)) -> UserOut:
    return serialize_user(user)


@router.get("/demo-accounts")
def get_demo_accounts() -> dict:
    """Only exposed outside production. Lists any local accounts if bootstrapped."""
    if settings.is_production:
        raise HTTPException(status_code=404, detail="Not found.")
    return {
        "poc_mode": True,
        "note": (
            "No hard-coded corridor or demo passwords are committed. "
            "Use backend/seed.py --bootstrap-admin (or register via API/UI) when ready to test locally."
        ),
        "production_note": "Production deployment replaces manual verification with ABDM/HFR + OTP/SSO.",
    }
