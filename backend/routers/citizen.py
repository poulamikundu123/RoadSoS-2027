"""Citizen role routes (optional login — ICE medical card & own SOS history)."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.auth import require_citizen
from backend.db import get_db
from backend.models import CitizenProfile, Incident, User, iso_utc, utcnow
from backend.schemas import CitizenProfileIn, CitizenProfileOut
from backend.services.serializers import serialize_alert_full

router = APIRouter(prefix="/api/citizen", tags=["citizen"])


@router.get("/profile", response_model=CitizenProfileOut)
def get_citizen_profile(
    user: User = Depends(require_citizen),
    db: Session = Depends(get_db),
) -> CitizenProfileOut:
    profile = db.scalar(select(CitizenProfile).where(CitizenProfile.user_id == user.id))
    if profile is None:
        return CitizenProfileOut()
    try:
        contacts = json.loads(profile.ice_contacts_json or "[]")
    except ValueError:
        contacts = []
    return CitizenProfileOut(
        blood_group=profile.blood_group,
        allergies=profile.allergies or "",
        chronic_conditions=profile.chronic_conditions or "",
        ice_contacts=contacts,
        updated_at=iso_utc(profile.updated_at),
    )


@router.put("/profile", response_model=CitizenProfileOut)
def update_citizen_profile(
    payload: CitizenProfileIn,
    user: User = Depends(require_citizen),
    db: Session = Depends(get_db),
) -> CitizenProfileOut:
    profile = db.scalar(select(CitizenProfile).where(CitizenProfile.user_id == user.id))
    if profile is None:
        profile = CitizenProfile(user_id=user.id)
        db.add(profile)
    profile.blood_group = payload.blood_group
    profile.allergies = payload.allergies.strip()
    profile.chronic_conditions = payload.chronic_conditions.strip()
    profile.ice_contacts_json = json.dumps([c.model_dump() for c in payload.ice_contacts])
    profile.updated_at = utcnow()
    db.commit()
    db.refresh(profile)
    return CitizenProfileOut(
        blood_group=profile.blood_group,
        allergies=profile.allergies,
        chronic_conditions=profile.chronic_conditions,
        ice_contacts=payload.ice_contacts,
        updated_at=iso_utc(profile.updated_at),
    )


@router.get("/incidents")
def list_my_incidents(
    user: User = Depends(require_citizen),
    db: Session = Depends(get_db),
) -> dict:
    """Strictly scoped to incidents created by this citizen account."""
    rows = db.scalars(
        select(Incident)
        .where(Incident.reporter_user_id == user.id)
        .order_by(Incident.created_at.desc())
        .limit(50)
    ).unique().all()
    return {
        "count": len(rows),
        "incidents": [serialize_alert_full(inc).model_dump() for inc in rows],
    }
