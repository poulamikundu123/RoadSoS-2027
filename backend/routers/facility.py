"""Facility Desk routes (Hospital / Trauma Center / Blood Bank).

Key guarantees:
- Pending/rejected/revoked facilities can view/edit own draft ONLY (403 on all alerts).
- Verified facilities inside coverage radius receive ANONYMIZED previews pre-accept.
- Accepting uses an atomic conditional SQL UPDATE (prevents double-assignment races).
- Raising trauma_tier post-approval keeps the verified tier active while setting
  pending_trauma_tier + verification_status='reverify' for SuperAdmin review.
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from backend.auth import require_facility_user, require_verified_facility
from backend.db import get_db
from backend.models import Facility, Incident, IncidentEvent, User, utcnow
from backend.schemas import (
    FacilityOut,
    FacilitySMSIntakeIn,
    FacilityStatusAdvanceIn,
    FacilityUpdateIn,
)
from backend.services.routing import TRAUMA_TIER_RANK, haversine_km
from backend.services.serializers import (
    generate_public_code,
    parse_flags,
    serialize_alert_anonymized,
    serialize_alert_full,
    serialize_facility,
    write_audit_log,
)
from backend.services.sms_codec import decode_sms_packet, encode_sms_packet
from backend.services.triage import build_edar_export, build_pre_arrival_checklist

router = APIRouter(prefix="/api/facility", tags=["facility"])

ALLOWED_FACILITY_TRANSITIONS = {
    "accepted": {"bay_ready"},
    "bay_ready": {"arrived"},
}


@router.get("/me", response_model=FacilityOut)
def get_my_facility(
    pair: tuple[User, Facility] = Depends(require_facility_user),
) -> FacilityOut:
    _, facility = pair
    return serialize_facility(facility)


@router.patch("/me", response_model=FacilityOut)
def update_my_facility(
    payload: FacilityUpdateIn,
    pair: tuple[User, Facility] = Depends(require_facility_user),
    db: Session = Depends(get_db),
) -> FacilityOut:
    user, facility = pair
    before = {
        "is_accepting": facility.is_accepting,
        "service_radius_km": facility.service_radius_km,
        "trauma_tier": facility.trauma_tier,
        "has_24x7_er": facility.has_24x7_er,
        "has_ct_scan": facility.has_ct_scan,
        "has_blood_bank": facility.has_blood_bank,
        "verification_status": facility.verification_status,
    }

    if payload.is_accepting is not None:
        facility.is_accepting = payload.is_accepting
    if payload.service_radius_km is not None:
        facility.service_radius_km = payload.service_radius_km
    if payload.has_24x7_er is not None and facility.facility_type != "blood_bank":
        facility.has_24x7_er = payload.has_24x7_er
    if payload.has_ct_scan is not None and facility.facility_type != "blood_bank":
        facility.has_ct_scan = payload.has_ct_scan
    if payload.has_blood_bank is not None and facility.facility_type != "blood_bank":
        facility.has_blood_bank = payload.has_blood_bank
    if payload.phone is not None:
        facility.phone = payload.phone
    if payload.address is not None:
        facility.address = payload.address.strip()

    tier_reverify_triggered = False
    if payload.trauma_tier is not None and facility.facility_type != "blood_bank":
        cur_rank = TRAUMA_TIER_RANK.get(facility.trauma_tier, 0)
        new_rank = TRAUMA_TIER_RANK.get(payload.trauma_tier, 0)
        if facility.verification_status in ("verified", "reverify") and new_rank > cur_rank:
            # Keep currently approved tier live while flagging the upgrade for SuperAdmin!
            facility.pending_trauma_tier = payload.trauma_tier
            facility.verification_status = "reverify"
            tier_reverify_triggered = True
        elif facility.verification_status in ("verified", "reverify") and new_rank <= cur_rank:
            facility.trauma_tier = payload.trauma_tier
            facility.pending_trauma_tier = None
            if facility.verification_status == "reverify":
                facility.verification_status = "verified"
        else:
            # Draft update while still pending/rejected
            facility.trauma_tier = payload.trauma_tier

    facility.status_updated_at = utcnow()
    write_audit_log(
        db,
        actor=user,
        action="facility_tier_reverify_requested" if tier_reverify_triggered else "facility_self_updated",
        target_type="facility",
        target_id=facility.id,
        reason=(
            f"Requested tier upgrade to {payload.trauma_tier} (current tier remains live)"
            if tier_reverify_triggered
            else "Facility updated capability/status settings"
        ),
        payload={
            "before": before,
            "after": {
                "is_accepting": facility.is_accepting,
                "service_radius_km": facility.service_radius_km,
                "trauma_tier": facility.trauma_tier,
                "pending_trauma_tier": facility.pending_trauma_tier,
                "has_24x7_er": facility.has_24x7_er,
                "has_ct_scan": facility.has_ct_scan,
                "has_blood_bank": facility.has_blood_bank,
                "verification_status": facility.verification_status,
            },
        },
    )
    db.commit()
    db.refresh(facility)
    return serialize_facility(facility)


def _incident_visible_to_facility(inc: Incident, fac: Facility) -> bool:
    if inc.assigned_facility_id == fac.id:
        return True
    if inc.status in ("resolved", "false_alarm"):
        return False
    dist = haversine_km(inc.lat, inc.lng, fac.lat, fac.lng)
    if dist > fac.service_radius_km and inc.recommended_facility_id != fac.id:
        return False
    if fac.facility_type == "blood_bank":
        flags = parse_flags(inc)
        return "BLD" in flags or inc.severity == "CR"
    return True


@router.get("/alerts")
def list_facility_alerts(
    include_claimed_by_others: bool = Query(False),
    pair: tuple[User, Facility] = Depends(require_verified_facility),
    db: Session = Depends(get_db),
) -> dict:
    _, fac = pair
    rows = db.scalars(
        select(Incident).order_by(Incident.created_at.desc()).limit(200)
    ).unique().all()

    alerts = []
    for inc in rows:
        if not _incident_visible_to_facility(inc, fac):
            continue
        if (
            not include_claimed_by_others
            and inc.assigned_facility_id is not None
            and inc.assigned_facility_id != fac.id
        ):
            continue

        if inc.assigned_facility_id == fac.id:
            alerts.append(serialize_alert_full(inc, fac).model_dump())
        else:
            alerts.append(serialize_alert_anonymized(inc, fac).model_dump())

    return {
        "facility_id": fac.id,
        "facility_name": fac.name,
        "service_radius_km": fac.service_radius_km,
        "is_accepting": fac.is_accepting,
        "count": len(alerts),
        "alerts": alerts,
    }


@router.get("/alerts/{incident_id}")
def get_facility_alert(
    incident_id: int,
    pair: tuple[User, Facility] = Depends(require_verified_facility),
    db: Session = Depends(get_db),
) -> dict:
    _, fac = pair
    inc = db.scalar(select(Incident).where(Incident.id == incident_id))
    if inc is None:
        raise HTTPException(status_code=404, detail="Incident not found.")
    if not _incident_visible_to_facility(inc, fac):
        raise HTTPException(status_code=403, detail="Incident is outside your authorized coverage area.")
    if inc.assigned_facility_id == fac.id:
        return serialize_alert_full(inc, fac).model_dump()
    return serialize_alert_anonymized(inc, fac).model_dump()


@router.post("/alerts/{incident_id}/accept")
def accept_alert(
    incident_id: int,
    pair: tuple[User, Facility] = Depends(require_verified_facility),
    db: Session = Depends(get_db),
) -> dict:
    """Atomic conditional claim — prevents two hospitals double-accepting the same crash."""
    user, fac = pair
    if not fac.is_accepting:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Your facility is currently set to Diverting. Switch to Accepting before claiming alerts.",
        )

    inc = db.scalar(select(Incident).where(Incident.id == incident_id))
    if inc is None:
        raise HTTPException(status_code=404, detail="Incident not found.")
    if not _incident_visible_to_facility(inc, fac):
        raise HTTPException(status_code=403, detail="Incident is outside your coverage radius.")

    now = utcnow()
    result = db.execute(
        update(Incident)
        .where(
            Incident.id == incident_id,
            Incident.status == "reported",
            Incident.assigned_facility_id.is_(None),
        )
        .values(
            assigned_facility_id=fac.id,
            status="accepted",
            accepted_at=now,
        )
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Alert has already been claimed by another facility or is no longer active.",
        )

    db.add(
        IncidentEvent(
            incident_id=incident_id,
            actor_user_id=user.id,
            actor_role="facility",
            event_type="accepted",
            note=f"Accepted & bay preparation initiated by {fac.name}.",
        )
    )
    db.commit()

    refreshed = db.scalar(select(Incident).where(Incident.id == incident_id))
    return serialize_alert_full(refreshed, fac).model_dump()


@router.post("/alerts/{incident_id}/status")
def advance_alert_status(
    incident_id: int,
    payload: FacilityStatusAdvanceIn,
    pair: tuple[User, Facility] = Depends(require_verified_facility),
    db: Session = Depends(get_db),
) -> dict:
    user, fac = pair
    inc = db.scalar(select(Incident).where(Incident.id == incident_id))
    if inc is None:
        raise HTTPException(status_code=404, detail="Incident not found.")
    if inc.assigned_facility_id != fac.id:
        raise HTTPException(status_code=403, detail="Only the accepting facility can update this incident.")

    allowed = ALLOWED_FACILITY_TRANSITIONS.get(inc.status, set())
    if payload.status not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot transition incident from '{inc.status}' to '{payload.status}'.",
        )

    now = utcnow()
    inc.status = payload.status
    if payload.status == "bay_ready":
        inc.bay_ready_at = now
    elif payload.status == "arrived":
        inc.arrived_at = now

    db.add(
        IncidentEvent(
            incident_id=inc.id,
            actor_user_id=user.id,
            actor_role="facility",
            event_type=payload.status,
            note=payload.note.strip() or f"Status updated to {payload.status} by {fac.name}.",
        )
    )
    db.commit()
    db.refresh(inc)
    return serialize_alert_full(inc, fac).model_dump()


@router.post("/sms-intake")
def sms_intake(
    payload: FacilitySMSIntakeIn,
    pair: tuple[User, Facility] = Depends(require_verified_facility),
    db: Session = Depends(get_db),
) -> dict:
    """Decode a raw 2G RS27;... SMS received on the desk phone (optionally log incident)."""
    user, fac = pair
    decoded = decode_sms_packet(payload.raw_text)
    checklist = []
    if decoded["parsed"]:
        checklist = build_pre_arrival_checklist(
            severity=decoded["severity"] or "CR",
            mechanism=decoded["mechanism"] or "OTH",
            flags=decoded["flags"],
            victim_count=decoded["victim_count"] or 1,
            blood_group=decoded["blood_group"] or "UNK",
        )

    created_incident = None
    if payload.create_incident:
        if not decoded["parsed"] or decoded["lat"] is None or decoded["lng"] is None:
            raise HTTPException(
                status_code=400,
                detail="Cannot create incident from unparsed SMS or SMS missing GPS coordinates.",
            )
        re_encoded = encode_sms_packet(
            lat=decoded["lat"],
            lng=decoded["lng"],
            severity=decoded["severity"] or "CR",
            mechanism=decoded["mechanism"] or "OTH",
            flags=decoded["flags"],
            victim_count=decoded["victim_count"] or 1,
            blood_group=decoded["blood_group"] or "UNK",
            allergy=decoded["allergy"] if decoded["allergy"] != "None" else "",
            landmark=decoded["landmark"] or "",
            timestamp=decoded["timestamp"],
        )
        now = utcnow()
        assign = payload.auto_accept and fac.is_accepting
        inc = Incident(
            public_code=generate_public_code("SMS"),
            reporter_user_id=None,
            source_channel="sms_decode",
            lat=decoded["lat"],
            lng=decoded["lng"],
            severity=decoded["severity"] or "CR",
            mechanism=decoded["mechanism"] or "OTH",
            flags_json=json.dumps(decoded["flags"]),
            victim_count=decoded["victim_count"] or 1,
            blood_group=decoded["blood_group"] or "UNK",
            allergies="" if decoded["allergy"] in (None, "None") else decoded["allergy"],
            landmark_note=decoded["landmark"] or "",
            sms_packet=re_encoded["packet"],
            assigned_facility_id=fac.id if assign else None,
            status="accepted" if assign else "reported",
            accepted_at=now if assign else None,
        )
        db.add(inc)
        db.flush()
        db.add(
            IncidentEvent(
                incident_id=inc.id,
                actor_user_id=user.id,
                actor_role="facility",
                event_type="sms_decoded",
                note=f"Logged from raw 2G SMS packet by {fac.name}.",
            )
        )
        if assign:
            db.add(
                IncidentEvent(
                    incident_id=inc.id,
                    actor_user_id=user.id,
                    actor_role="facility",
                    event_type="accepted",
                    note=f"Auto-accepted by {fac.name} during SMS intake.",
                )
            )
        db.commit()
        db.refresh(inc)
        created_incident = (
            serialize_alert_full(inc, fac).model_dump()
            if assign
            else serialize_alert_anonymized(inc, fac).model_dump()
        )

    return {
        "decoded": {**decoded, "checklist": checklist},
        "incident": created_incident,
    }


@router.get("/alerts/{incident_id}/edar-export")
def export_facility_edar(
    incident_id: int,
    pair: tuple[User, Facility] = Depends(require_verified_facility),
    db: Session = Depends(get_db),
) -> dict:
    _, fac = pair
    inc = db.scalar(select(Incident).where(Incident.id == incident_id))
    if inc is None:
        raise HTTPException(status_code=404, detail="Incident not found.")
    if inc.assigned_facility_id != fac.id:
        raise HTTPException(status_code=403, detail="Only the accepting facility can export this case's eDAR record.")
    nearest = (
        db.scalar(select(Facility).where(Facility.id == inc.nearest_facility_id))
        if inc.nearest_facility_id
        else None
    )
    return build_edar_export(inc, receiving_facility=fac, nearest_facility=nearest)
