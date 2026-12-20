"""SuperAdmin routes (District Road Safety Coordinator / 108 Authority).

Every approval, rejection, revocation, manual assignment, and close action
is permanently recorded in audit_logs with actor, timestamp, and reason.
"""

from __future__ import annotations

import json
import statistics
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.auth import require_admin
from backend.db import get_db
from backend.models import AuditLog, Facility, Incident, IncidentEvent, User, iso_utc, utcnow
from backend.schemas import (
    AdminFacilityCreateIn,
    AdminFacilityDecisionIn,
    AdminFacilityUpdateIn,
    AdminIncidentAssignIn,
    AdminIncidentCloseIn,
    AdminIncidentCreateIn,
    FacilityOut,
    VerificationStatus,
)
from backend.services.routing import recommend_facilities
from backend.services.serializers import (
    generate_public_code,
    serialize_alert_full,
    serialize_audit_log,
    serialize_facility,
    write_audit_log,
)
from backend.services.sms_codec import encode_sms_packet, normalize_flags
from backend.services.triage import build_edar_export, classify_severity

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/overview")
def admin_overview(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    facilities = db.scalars(select(Facility)).all()
    incidents = db.scalars(select(Incident).order_by(Incident.created_at.desc()).limit(200)).unique().all()

    fac_by_id = {f.id: f for f in facilities}
    accept_deltas = []
    for inc in incidents:
        if inc.created_at and inc.accepted_at:
            s = inc.created_at.replace(tzinfo=None)
            e = inc.accepted_at.replace(tzinfo=None)
            accept_deltas.append(max(0.0, (e - s).total_seconds() / 60.0))

    active_incidents = [i for i in incidents if i.status not in ("resolved", "false_alarm")]
    kpis = {
        "incidents_total": len(incidents),
        "incidents_active": len(active_incidents),
        "secondary_transfers_avoided": sum(1 for i in incidents if i.secondary_transfer_avoided),
        "median_report_to_accept_min": round(statistics.median(accept_deltas), 2) if accept_deltas else None,
        "facilities_total": len(facilities),
        "facilities_pending": sum(1 for f in facilities if f.verification_status == "pending"),
        "facilities_reverify": sum(1 for f in facilities if f.verification_status == "reverify"),
        "facilities_verified_accepting": sum(
            1 for f in facilities if f.verification_status in ("verified", "reverify") and f.is_accepting
        ),
        "facilities_verified_diverting": sum(
            1 for f in facilities if f.verification_status in ("verified", "reverify") and not f.is_accepting
        ),
    }

    return {
        "kpis": kpis,
        "incidents": [
            serialize_alert_full(inc, fac_by_id.get(inc.assigned_facility_id)).model_dump()
            for inc in incidents
        ],
    }


@router.get("/facilities")
def list_all_facilities(
    verification_status: Optional[VerificationStatus] = Query(None),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    stmt = select(Facility).order_by(Facility.created_at.desc())
    if verification_status:
        stmt = stmt.where(Facility.verification_status == verification_status)
    rows = db.scalars(stmt).all()
    return {
        "count": len(rows),
        "facilities": [serialize_facility(f).model_dump() for f in rows],
    }


@router.post("/facilities", response_model=FacilityOut, status_code=status.HTTP_201_CREATED)
def create_facility_admin(
    payload: AdminFacilityCreateIn,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> FacilityOut:
    now = utcnow()
    fac = Facility(
        name=payload.name.strip(),
        facility_type=payload.facility_type,
        trauma_tier=payload.trauma_tier,
        has_24x7_er=payload.has_24x7_er,
        has_ct_scan=payload.has_ct_scan,
        has_blood_bank=payload.has_blood_bank,
        is_accepting=payload.is_accepting,
        service_radius_km=payload.service_radius_km,
        lat=payload.lat,
        lng=payload.lng,
        phone=payload.phone,
        address=payload.address.strip(),
        data_source=payload.data_source,
        verification_status=payload.verification_status,
        verified_by=admin.id if payload.verification_status == "verified" else None,
        verified_at=now if payload.verification_status == "verified" else None,
        status_updated_at=now,
    )
    db.add(fac)
    db.flush()
    write_audit_log(
        db,
        actor=admin,
        action="admin_facility_created",
        target_type="facility",
        target_id=fac.id,
        reason="Added by SuperAdmin",
        payload={"name": fac.name, "trauma_tier": fac.trauma_tier, "data_source": fac.data_source},
    )
    db.commit()
    db.refresh(fac)
    return serialize_facility(fac)


@router.patch("/facilities/{facility_id}", response_model=FacilityOut)
def update_facility_admin(
    facility_id: int,
    payload: AdminFacilityUpdateIn,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> FacilityOut:
    fac = db.scalar(select(Facility).where(Facility.id == facility_id))
    if fac is None:
        raise HTTPException(status_code=404, detail="Facility not found.")

    changes = {}
    for field in (
        "name",
        "facility_type",
        "trauma_tier",
        "has_24x7_er",
        "has_ct_scan",
        "has_blood_bank",
        "is_accepting",
        "service_radius_km",
        "lat",
        "lng",
        "phone",
        "address",
        "data_source",
    ):
        val = getattr(payload, field)
        if val is not None:
            if isinstance(val, str):
                val = val.strip()
            changes[field] = {"old": getattr(fac, field), "new": val}
            setattr(fac, field, val)

    fac.status_updated_at = utcnow()
    write_audit_log(
        db,
        actor=admin,
        action="admin_facility_updated",
        target_type="facility",
        target_id=fac.id,
        reason=payload.reason.strip(),
        payload=changes,
    )
    db.commit()
    db.refresh(fac)
    return serialize_facility(fac)


@router.post("/facilities/{facility_id}/decision", response_model=FacilityOut)
def decide_facility_verification(
    facility_id: int,
    payload: AdminFacilityDecisionIn,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> FacilityOut:
    fac = db.scalar(select(Facility).where(Facility.id == facility_id))
    if fac is None:
        raise HTTPException(status_code=404, detail="Facility not found.")

    old_status = fac.verification_status
    old_tier = fac.trauma_tier
    now = utcnow()

    if payload.decision == "approve":
        if payload.trauma_tier is not None:
            fac.trauma_tier = payload.trauma_tier
        elif fac.verification_status == "reverify" and fac.pending_trauma_tier:
            fac.trauma_tier = fac.pending_trauma_tier
        fac.pending_trauma_tier = None
        fac.verification_status = "verified"
        fac.verified_by = admin.id
        fac.verified_at = now
    elif payload.decision == "reject":
        fac.pending_trauma_tier = None
        fac.verification_status = "rejected"
    else:  # revoke
        fac.pending_trauma_tier = None
        fac.verification_status = "revoked"
        fac.is_accepting = False

    fac.status_updated_at = now
    write_audit_log(
        db,
        actor=admin,
        action=f"facility_{payload.decision}",
        target_type="facility",
        target_id=fac.id,
        reason=payload.reason.strip(),
        payload={
            "old_status": old_status,
            "new_status": fac.verification_status,
            "old_tier": old_tier,
            "new_tier": fac.trauma_tier,
        },
    )
    db.commit()
    db.refresh(fac)
    return serialize_facility(fac)


@router.post("/incidents", status_code=status.HTTP_201_CREATED)
def create_manual_incident(
    payload: AdminIncidentCreateIn,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Manual 108 dispatcher entry — bypasses citizen cooldown."""
    clean_flags = normalize_flags(payload.flags)
    computed_sev = classify_severity(clean_flags, payload.victim_count)
    sev_rank = {"MN": 1, "MD": 2, "CR": 3}
    effective_sev = computed_sev if sev_rank[computed_sev] > sev_rank[payload.severity] else payload.severity

    encoded = encode_sms_packet(
        lat=payload.lat,
        lng=payload.lng,
        severity=effective_sev,
        mechanism=payload.mechanism,
        flags=clean_flags,
        victim_count=payload.victim_count,
        blood_group=payload.blood_group,
        allergy=payload.allergies,
        landmark=payload.landmark_note,
    )
    routing = recommend_facilities(
        db,
        lat=payload.lat,
        lng=payload.lng,
        severity=effective_sev,
        flags=clean_flags,
        weather_context=payload.weather_context,
        offline=False,
    )

    assigned_fac = None
    now = utcnow()
    if payload.assign_facility_id is not None:
        assigned_fac = db.scalar(select(Facility).where(Facility.id == payload.assign_facility_id))
        if assigned_fac is None:
            raise HTTPException(status_code=404, detail="Assigned facility not found.")

    inc = Incident(
        public_code=generate_public_code("108"),
        reporter_user_id=admin.id,
        source_channel="admin_108",
        lat=payload.lat,
        lng=payload.lng,
        severity=effective_sev,
        mechanism=payload.mechanism,
        flags_json=json.dumps(clean_flags),
        victim_count=payload.victim_count,
        blood_group=payload.blood_group,
        allergies=payload.allergies.strip(),
        chronic_conditions=payload.chronic_conditions.strip(),
        victim_name=payload.victim_name.strip(),
        reporter_phone=payload.reporter_phone or "",
        landmark_note=payload.landmark_note.strip(),
        sms_packet=encoded["packet"],
        recommended_facility_id=routing["recommended"]["id"] if routing["recommended"] else None,
        nearest_facility_id=routing["nearest"]["id"] if routing["nearest"] else None,
        assigned_facility_id=assigned_fac.id if assigned_fac else None,
        secondary_transfer_avoided=bool(routing["secondary_transfer_avoided"]),
        status="accepted" if assigned_fac else "reported",
        accepted_at=now if assigned_fac else None,
        weather_context=payload.weather_context,
    )
    db.add(inc)
    db.flush()
    db.add(
        IncidentEvent(
            incident_id=inc.id,
            actor_user_id=admin.id,
            actor_role="admin",
            event_type="reported",
            note=f"Manual 108 incident logged: {payload.reason.strip()}",
        )
    )
    if assigned_fac:
        db.add(
            IncidentEvent(
                incident_id=inc.id,
                actor_user_id=admin.id,
                actor_role="admin",
                event_type="admin_assigned",
                note=f"Assigned immediately to {assigned_fac.name}.",
            )
        )
    write_audit_log(
        db,
        actor=admin,
        action="admin_incident_created",
        target_type="incident",
        target_id=inc.id,
        reason=payload.reason.strip(),
        payload={"public_code": inc.public_code, "assigned_facility_id": inc.assigned_facility_id},
    )
    db.commit()
    db.refresh(inc)
    return serialize_alert_full(inc, assigned_fac).model_dump()


@router.post("/incidents/{incident_id}/assign")
def assign_or_reassign_incident(
    incident_id: int,
    payload: AdminIncidentAssignIn,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    inc = db.scalar(select(Incident).where(Incident.id == incident_id))
    if inc is None:
        raise HTTPException(status_code=404, detail="Incident not found.")
    if inc.status in ("resolved", "false_alarm"):
        raise HTTPException(status_code=409, detail="Cannot reassign a closed incident.")

    fac = db.scalar(select(Facility).where(Facility.id == payload.facility_id))
    if fac is None:
        raise HTTPException(status_code=404, detail="Target facility not found.")
    if fac.verification_status not in ("verified", "reverify"):
        raise HTTPException(status_code=409, detail="Target facility is not verified.")

    prev_fac_id = inc.assigned_facility_id
    inc.assigned_facility_id = fac.id
    if inc.status == "reported":
        inc.status = "accepted"
        inc.accepted_at = utcnow()

    db.add(
        IncidentEvent(
            incident_id=inc.id,
            actor_user_id=admin.id,
            actor_role="admin",
            event_type="admin_reassigned" if prev_fac_id else "admin_assigned",
            note=f"Assigned to {fac.name}. Reason: {payload.reason.strip()}",
        )
    )
    write_audit_log(
        db,
        actor=admin,
        action="admin_incident_assigned",
        target_type="incident",
        target_id=inc.id,
        reason=payload.reason.strip(),
        payload={"previous_facility_id": prev_fac_id, "new_facility_id": fac.id},
    )
    db.commit()
    db.refresh(inc)
    return serialize_alert_full(inc, fac).model_dump()


@router.post("/incidents/{incident_id}/close")
def close_incident(
    incident_id: int,
    payload: AdminIncidentCloseIn,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    inc = db.scalar(select(Incident).where(Incident.id == incident_id))
    if inc is None:
        raise HTTPException(status_code=404, detail="Incident not found.")

    old_status = inc.status
    inc.status = payload.status
    inc.resolved_at = utcnow()
    db.add(
        IncidentEvent(
            incident_id=inc.id,
            actor_user_id=admin.id,
            actor_role="admin",
            event_type=payload.status,
            note=f"Closed by SuperAdmin: {payload.reason.strip()}",
        )
    )
    write_audit_log(
        db,
        actor=admin,
        action=f"admin_incident_{payload.status}",
        target_type="incident",
        target_id=inc.id,
        reason=payload.reason.strip(),
        payload={"old_status": old_status, "new_status": payload.status},
    )
    db.commit()
    db.refresh(inc)
    assigned_fac = (
        db.scalar(select(Facility).where(Facility.id == inc.assigned_facility_id))
        if inc.assigned_facility_id
        else None
    )
    return serialize_alert_full(inc, assigned_fac).model_dump()


@router.get("/audit-logs")
def list_audit_logs(
    limit: int = Query(100, ge=1, le=500),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit)).all()
    return {
        "count": len(rows),
        "logs": [serialize_audit_log(r).model_dump() for r in rows],
    }


@router.get("/edar-bundle")
def export_district_edar_bundle(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    facilities = db.scalars(select(Facility)).all()
    fac_by_id = {f.id: f for f in facilities}
    incidents = db.scalars(select(Incident).order_by(Incident.created_at.desc())).unique().all()
    exports = [
        build_edar_export(
            inc,
            receiving_facility=fac_by_id.get(inc.assigned_facility_id),
            nearest_facility=fac_by_id.get(inc.nearest_facility_id),
        )
        for inc in incidents
    ]
    return {
        "schema_version": "roadsos-edar-bundle-v1",
        "exported_at_utc": iso_utc(utcnow()),
        "count": len(exports),
        "disclaimer": (
            "Aligned conceptually to MoRTH iRAD/eDAR fields for downstream compatibility. "
            "Not an official NIC/MoRTH production submission."
        ),
        "records": exports,
    }
