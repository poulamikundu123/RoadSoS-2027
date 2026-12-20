"""Shared ORM-to-schema serialization & audit-logging helpers."""

from __future__ import annotations

import json
import secrets
from typing import Optional

from sqlalchemy.orm import Session

from backend.models import (
    AuditLog,
    Facility,
    Incident,
    IncidentEvent,
    User,
    iso_utc,
)
from backend.schemas import (
    AlertAnonymizedOut,
    AlertAssignedOut,
    AuditLogOut,
    FacilityOut,
    IncidentEventOut,
    UserOut,
)
from backend.services.routing import estimate_road_and_eta
from backend.services.triage import build_pre_arrival_checklist


def serialize_facility(fac: Facility) -> FacilityOut:
    return FacilityOut(
        id=fac.id,
        name=fac.name,
        facility_type=fac.facility_type,
        trauma_tier=fac.trauma_tier,
        pending_trauma_tier=fac.pending_trauma_tier,
        has_24x7_er=bool(fac.has_24x7_er),
        has_ct_scan=bool(fac.has_ct_scan),
        has_blood_bank=bool(fac.has_blood_bank),
        is_accepting=bool(fac.is_accepting),
        service_radius_km=float(fac.service_radius_km),
        lat=float(fac.lat),
        lng=float(fac.lng),
        phone=fac.phone,
        address=fac.address or "",
        verification_status=fac.verification_status,
        data_source=fac.data_source,
        verified_at=iso_utc(fac.verified_at),
        status_updated_at=iso_utc(fac.status_updated_at),
    )


def serialize_user(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        role=user.role,
        full_name=user.full_name,
        phone=user.phone,
        facility_id=user.facility_id,
        facility=serialize_facility(user.facility) if user.facility else None,
    )


def parse_flags(incident: Incident) -> list[str]:
    try:
        data = json.loads(incident.flags_json or "[]")
        return [str(x) for x in data] if isinstance(data, list) else []
    except ValueError:
        return []


def serialize_incident_event(ev: IncidentEvent) -> IncidentEventOut:
    return IncidentEventOut(
        id=ev.id,
        actor_role=ev.actor_role,
        event_type=ev.event_type,
        note=ev.note or "",
        created_at=iso_utc(ev.created_at) or "",
    )


def serialize_alert_anonymized(
    incident: Incident,
    facility: Facility,
) -> AlertAnonymizedOut:
    """Strictly strips victim identity, exact GPS, phone, allergies, and conditions."""
    route = estimate_road_and_eta(
        incident.lat,
        incident.lng,
        facility.lat,
        facility.lng,
        weather_context=incident.weather_context,
        offline=True,
    )
    return AlertAnonymizedOut(
        id=incident.id,
        public_code=incident.public_code,
        source_channel=incident.source_channel,
        status=incident.status,
        severity=incident.severity,
        mechanism=incident.mechanism,
        flags=parse_flags(incident),
        victim_count=incident.victim_count,
        blood_group=incident.blood_group,
        weather_context=incident.weather_context,
        distance_km=route["distance_km"],
        eta_min=route["eta_min"],
        eta_source=route["eta_source"],
        # Round coordinates to ~1.1 km cell before accept to protect scene/victim privacy
        approx_lat=round(incident.lat, 2),
        approx_lng=round(incident.lng, 2),
        is_recommended=(incident.recommended_facility_id == facility.id),
        is_assigned_to_me=(incident.assigned_facility_id == facility.id),
        is_claimed_by_other=(
            incident.assigned_facility_id is not None
            and incident.assigned_facility_id != facility.id
        ),
        created_at=iso_utc(incident.created_at) or "",
    )


def serialize_alert_full(
    incident: Incident,
    facility: Optional[Facility] = None,
) -> AlertAssignedOut:
    """Full ICE details unlocked ONLY for accepting facility or SuperAdmin."""
    flags = parse_flags(incident)
    dist_km = None
    eta_min = None
    eta_src = None
    if facility is not None:
        route = estimate_road_and_eta(
            incident.lat,
            incident.lng,
            facility.lat,
            facility.lng,
            weather_context=incident.weather_context,
            offline=True,
        )
        dist_km = route["distance_km"]
        eta_min = route["eta_min"]
        eta_src = route["eta_source"]

    checklist = build_pre_arrival_checklist(
        severity=incident.severity,
        mechanism=incident.mechanism,
        flags=flags,
        victim_count=incident.victim_count,
        blood_group=incident.blood_group,
    )
    return AlertAssignedOut(
        id=incident.id,
        public_code=incident.public_code,
        source_channel=incident.source_channel,
        status=incident.status,
        severity=incident.severity,
        mechanism=incident.mechanism,
        flags=flags,
        victim_count=incident.victim_count,
        blood_group=incident.blood_group,
        allergies=incident.allergies or "",
        chronic_conditions=incident.chronic_conditions or "",
        victim_name=incident.victim_name or "",
        reporter_phone=incident.reporter_phone or "",
        landmark_note=incident.landmark_note or "",
        sms_packet=incident.sms_packet,
        lat=round(incident.lat, 6),
        lng=round(incident.lng, 6),
        distance_km=dist_km,
        eta_min=eta_min,
        eta_source=eta_src,
        weather_context=incident.weather_context,
        recommended_facility_id=incident.recommended_facility_id,
        nearest_facility_id=incident.nearest_facility_id,
        assigned_facility_id=incident.assigned_facility_id,
        secondary_transfer_avoided=bool(incident.secondary_transfer_avoided),
        pre_arrival_checklist=checklist,
        events=[serialize_incident_event(ev) for ev in incident.events],
        created_at=iso_utc(incident.created_at) or "",
        accepted_at=iso_utc(incident.accepted_at),
        bay_ready_at=iso_utc(incident.bay_ready_at),
        arrived_at=iso_utc(incident.arrived_at),
        resolved_at=iso_utc(incident.resolved_at),
    )


def serialize_audit_log(row: AuditLog) -> AuditLogOut:
    try:
        payload = json.loads(row.payload_json or "{}")
        if not isinstance(payload, dict):
            payload = {}
    except ValueError:
        payload = {}
    return AuditLogOut(
        id=row.id,
        actor_user_id=row.actor_user_id,
        actor_role=row.actor_role,
        action=row.action,
        target_type=row.target_type,
        target_id=row.target_id,
        reason=row.reason or "",
        payload=payload,
        created_at=iso_utc(row.created_at) or "",
    )


def write_audit_log(
    db: Session,
    *,
    actor: User,
    action: str,
    target_type: str,
    target_id: int,
    reason: str = "",
    payload: Optional[dict] = None,
) -> None:
    db.add(
        AuditLog(
            actor_user_id=actor.id,
            actor_role=actor.role,
            action=action,
            target_type=target_type,
            target_id=target_id,
            reason=(reason or "")[:400],
            payload_json=json.dumps(payload or {}, default=str),
        )
    )


def generate_public_code(prefix: str = "INC") -> str:
    """Short unique incident code (e.g., INC-2026-A3F91C)."""
    return f"{prefix}-2026-{secrets.token_hex(3).upper()}"
