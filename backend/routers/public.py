"""Public / guest-first emergency routes (zero login wall for crash victims!)."""

from __future__ import annotations

import json
import time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.auth import get_optional_user
from backend.config import DATA_DIR, FRONTEND_DIST_DIR, settings
from backend.db import get_db
from backend.models import (
    CitizenProfile,
    Facility,
    Incident,
    IncidentEvent,
    User,
    iso_utc,
)
from backend.schemas import (
    FacilityOut,
    IncidentCreateIn,
    IncidentCreateOut,
    LanguageCode,
    RoutingRecommendIn,
    SMSDecodeIn,
    SMSDecodeOut,
    SMSEncodeIn,
    SMSEncodeOut,
    TriageEvaluateIn,
)
from backend.services.abuse import check_sos_duplicate_or_cooldown, hash_client_key, rate_limiter
from backend.services.crash_detector import get_replay_bundle, load_crash_config
from backend.services.optional_twilio import send_optional_twilio_sms
from backend.services.routing import haversine_km, recommend_facilities
from backend.services.serializers import generate_public_code, serialize_facility
from backend.services.sms_codec import decode_sms_packet, encode_sms_packet, normalize_flags
from backend.services.triage import (
    build_pre_arrival_checklist,
    classify_severity,
    evaluate_triage_case,
    get_protocols_for_lang,
)

router = APIRouter(prefix="/api", tags=["public"])

RULE_02_FAILURE_MATRIX = [
    {
        "condition": "Night / Low Visibility",
        "limitation": "Bystanders struggle to judge bleeding severity or landmarks; screen glare hampers reading.",
        "mitigation": "High-contrast panic cards + auto-embedded GPS + conservative 0.80x night ETA heuristic.",
    },
    {
        "condition": "Rain / Wet Screen",
        "limitation": "Wet touchscreens drop taps; phone dampening shifts inside pouches; travel slows.",
        "mitigation": "Large tap targets + optional speech readout + conservative 0.70x rain ETA heuristic.",
    },
    {
        "condition": "Rural Unpaved / Gravel Roads",
        "limitation": "Sustained vibration raises accelerometer false-positive risk.",
        "mitigation": "Two-stage post-impact quiet/tilt guard + 15s cancel countdown + disclosed gravel FP rate.",
    },
    {
        "condition": "Zero 2G / 4G Coverage",
        "limitation": "Neither HTTP API nor native sms: leaves device in dead zones.",
        "mitigation": "Offline deterministic triage works immediately; packet queued locally until 2G/4G returns.",
    },
    {
        "condition": "Loose Phone / Phone Drop",
        "limitation": "Concrete drop creates spike + sudden stillness that mimics a crash.",
        "mitigation": "Documented openly in synthetic crash evaluation; 15s loud cancel alarm prevents dispatch.",
    },
    {
        "condition": "Mobile Browser Backgrounding",
        "limitation": "iOS/Android browsers suspend DeviceMotion when locked or in battery-saver mode.",
        "mitigation": "Clearly disclosed limitation; native companion app planned post-pilot.",
    },
    {
        "condition": "Stale Facility Status",
        "limitation": "If an ER forgets to toggle Diverting, routing may point to a saturated facility.",
        "mitigation": "status_updated_at timestamps + SuperAdmin override + post-pilot ABDM/HFR integration.",
    },
    {
        "condition": "Regional TTS Voice Packs",
        "limitation": "Browser speechSynthesis may lack offline Hindi/Odia voices depending on OS.",
        "mitigation": "Visual EN/HI/OR cards always work offline; UI warns gracefully when TTS voice unavailable.",
    },
]


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    fac_total = db.scalar(select(func.count()).select_from(Facility)) or 0
    fac_verified = (
        db.scalar(
            select(func.count())
            .select_from(Facility)
            .where(Facility.verification_status.in_(("verified", "reverify")))
        )
        or 0
    )
    inc_total = db.scalar(select(func.count()).select_from(Incident)) or 0
    user_total = db.scalar(select(func.count()).select_from(User)) or 0
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.app_version,
        "env": settings.app_env,
        "database_dialect": db.bind.dialect.name if db.bind else "unknown",
        "counts": {
            "facilities_total": fac_total,
            "facilities_verified": fac_verified,
            "incidents_total": inc_total,
            "users_total": user_total,
        },
        "optional_integrations": {
            "osrm_enabled": settings.enable_osrm,
            "twilio_enabled": settings.twilio_enabled,
            "llm_enabled": settings.llm_enabled,
        },
        "frontend_built": (FRONTEND_DIST_DIR / "index.html").is_file(),
    }


@router.get("/facilities/nearby")
def get_nearby_facilities(
    lat: float = Query(..., ge=-90.0, le=90.0),
    lng: float = Query(..., ge=-180.0, le=180.0),
    radius_km: float = Query(35.0, ge=1.0, le=150.0),
    facility_type: Optional[str] = Query(None),
    include_diverting: bool = Query(True),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> dict:
    stmt = select(Facility).where(Facility.verification_status.in_(("verified", "reverify")))
    if facility_type:
        stmt = stmt.where(Facility.facility_type == facility_type)
    if not include_diverting:
        stmt = stmt.where(Facility.is_accepting.is_(True))

    rows = db.scalars(stmt).all()
    results = []
    for fac in rows:
        dist = haversine_km(lat, lng, fac.lat, fac.lng)
        if dist <= radius_km:
            item = serialize_facility(fac).model_dump()
            item["distance_km"] = round(dist * 1.30, 2)
            item["straight_line_km"] = round(dist, 2)
            results.append(item)

    results.sort(key=lambda x: x["straight_line_km"])
    return {
        "count": min(len(results), limit),
        "total_in_radius": len(results),
        "facilities": results[:limit],
    }


@router.post("/routing/recommend")
def post_routing_recommend(
    payload: RoutingRecommendIn,
    db: Session = Depends(get_db),
) -> dict:
    return recommend_facilities(
        db,
        lat=payload.lat,
        lng=payload.lng,
        severity=payload.severity,
        flags=payload.flags,
        weather_context=payload.weather_context,
        offline=payload.offline,
    )


@router.post("/sms/encode", response_model=SMSEncodeOut)
def post_sms_encode(payload: SMSEncodeIn) -> SMSEncodeOut:
    encoded = encode_sms_packet(
        lat=payload.lat,
        lng=payload.lng,
        severity=payload.severity,
        mechanism=payload.mechanism,
        flags=payload.flags,
        victim_count=payload.victim_count,
        blood_group=payload.blood_group,
        allergy=payload.allergy,
        landmark=payload.landmark,
        timestamp=payload.timestamp,
    )
    return SMSEncodeOut(**encoded)


@router.post("/sms/decode", response_model=SMSDecodeOut)
def post_sms_decode(payload: SMSDecodeIn) -> SMSDecodeOut:
    decoded = decode_sms_packet(payload.text)
    checklist = []
    if decoded["parsed"]:
        checklist = build_pre_arrival_checklist(
            severity=decoded["severity"] or "CR",
            mechanism=decoded["mechanism"] or "OTH",
            flags=decoded["flags"],
            victim_count=decoded["victim_count"] or 1,
            blood_group=decoded["blood_group"] or "UNK",
        )
    return SMSDecodeOut(**decoded, checklist=checklist)


def count_notified_facilities(db: Session, lat: float, lng: float, severity: str, flags: list[str]) -> int:
    verified_accepting = db.scalars(
        select(Facility).where(
            Facility.verification_status.in_(("verified", "reverify")),
            Facility.is_accepting.is_(True),
        )
    ).all()
    count = 0
    for fac in verified_accepting:
        if fac.facility_type in ("police", "fire", "ambulance_hub", "defibrillator"):
            continue
        if fac.facility_type == "blood_bank" and "BLD" not in flags and severity != "CR":
            continue
        if haversine_km(lat, lng, fac.lat, fac.lng) <= fac.service_radius_km:
            count += 1
    return count


@router.post("/incidents", response_model=IncidentCreateOut, status_code=status.HTTP_201_CREATED)
def create_incident(
    payload: IncidentCreateIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
) -> IncidentCreateOut:
    """Guest-first SOS / auto-crash creation endpoint (NO CAPTCHA)."""
    client_key = hash_client_key(request)
    rate_limiter.check(f"sos:{client_key}", max_requests=15, window_seconds=60)

    clean_flags = normalize_flags(payload.flags)
    # Conservative escalation: never under-classify if critical flags are present
    computed_sev = classify_severity(clean_flags, payload.victim_count)
    sev_rank = {"MN": 1, "MD": 2, "CR": 3}
    effective_severity = (
        computed_sev if sev_rank[computed_sev] > sev_rank[payload.severity] else payload.severity
    )

    dup, cooldown_err = check_sos_duplicate_or_cooldown(
        db,
        reporter_user=current_user,
        client_key=client_key,
        lat=payload.lat,
        lng=payload.lng,
        severity=effective_severity,
    )
    if dup is not None:
        encoded_dup = encode_sms_packet(
            lat=dup.lat,
            lng=dup.lng,
            severity=dup.severity,
            mechanism=dup.mechanism,
            flags=json.loads(dup.flags_json or "[]"),
            victim_count=dup.victim_count,
            blood_group=dup.blood_group,
            allergy=dup.allergies,
            landmark=dup.landmark_note,
            timestamp=int(dup.created_at.timestamp()) if dup.created_at else int(time.time()),
        )
        routing_dup = recommend_facilities(
            db,
            lat=dup.lat,
            lng=dup.lng,
            severity=dup.severity,
            flags=json.loads(dup.flags_json or "[]"),
            weather_context=dup.weather_context,
            offline=True,
        )
        return IncidentCreateOut(
            id=dup.id,
            public_code=dup.public_code,
            status=dup.status,
            duplicate=True,
            sms_packet=dup.sms_packet,
            septet_count=encoded_dup["septet_count"],
            fits_single_sms=encoded_dup["fits_single_sms"],
            sms_uri_template=encoded_dup["sms_uri_template"],
            notified_facilities_count=count_notified_facilities(
                db, dup.lat, dup.lng, dup.severity, json.loads(dup.flags_json or "[]")
            ),
            routing=routing_dup,
            created_at=iso_utc(dup.created_at) or "",
            twilio_status="skipped_duplicate",
        )
    if cooldown_err is not None:
        raise HTTPException(status_code=429, detail=cooldown_err)

    # Pull ICE profile defaults for logged-in citizens if not explicitly sent
    blood_group = payload.blood_group
    allergies = payload.allergies.strip()
    chronic = payload.chronic_conditions.strip()
    victim_name = payload.victim_name.strip()
    reporter_phone = payload.reporter_phone or ""
    ice_contacts: list[dict] = []

    if current_user is not None and current_user.role == "citizen":
        profile = db.scalar(select(CitizenProfile).where(CitizenProfile.user_id == current_user.id))
        if not victim_name:
            victim_name = current_user.full_name
        if not reporter_phone and current_user.phone:
            reporter_phone = current_user.phone
        if profile is not None:
            if blood_group == "UNK" and profile.blood_group:
                blood_group = profile.blood_group
            if not allergies and profile.allergies:
                allergies = profile.allergies
            if not chronic and profile.chronic_conditions:
                chronic = profile.chronic_conditions
            try:
                ice_contacts = json.loads(profile.ice_contacts_json or "[]")
            except ValueError:
                ice_contacts = []

    encoded = encode_sms_packet(
        lat=payload.lat,
        lng=payload.lng,
        severity=effective_severity,
        mechanism=payload.mechanism,
        flags=clean_flags,
        victim_count=payload.victim_count,
        blood_group=blood_group,
        allergy=allergies,
        landmark=payload.landmark_note,
    )

    routing = recommend_facilities(
        db,
        lat=payload.lat,
        lng=payload.lng,
        severity=effective_severity,
        flags=clean_flags,
        weather_context=payload.weather_context,
        offline=False,
    )
    rec_id = routing["recommended"]["id"] if routing["recommended"] else None
    near_id = routing["nearest"]["id"] if routing["nearest"] else None

    inc = Incident(
        public_code=generate_public_code("INC"),
        reporter_user_id=current_user.id if current_user else None,
        reporter_client_key=client_key,
        source_channel=payload.source_channel,
        lat=payload.lat,
        lng=payload.lng,
        severity=effective_severity,
        mechanism=payload.mechanism,
        flags_json=json.dumps(clean_flags),
        victim_count=payload.victim_count,
        blood_group=blood_group,
        allergies=allergies,
        chronic_conditions=chronic,
        victim_name=victim_name,
        reporter_phone=reporter_phone,
        landmark_note=payload.landmark_note.strip(),
        sms_packet=encoded["packet"],
        recommended_facility_id=rec_id,
        nearest_facility_id=near_id,
        secondary_transfer_avoided=bool(routing["secondary_transfer_avoided"]),
        status="reported",
        weather_context=payload.weather_context,
    )
    db.add(inc)
    db.flush()
    db.add(
        IncidentEvent(
            incident_id=inc.id,
            actor_user_id=current_user.id if current_user else None,
            actor_role=current_user.role if current_user else "guest",
            event_type="reported",
            note=f"Alert created via {payload.source_channel} ({effective_severity}/{payload.mechanism}).",
        )
    )
    db.commit()
    db.refresh(inc)

    # Optional Twilio SMS fan-out (strictly no-op when unconfigured)
    twilio_status = "disabled_use_native_sms_uri"
    if settings.twilio_enabled and ice_contacts:
        first_phone = ice_contacts[0].get("phone", "")
        twilio_status = send_optional_twilio_sms(first_phone, encoded["packet"])

    notified_count = count_notified_facilities(db, inc.lat, inc.lng, effective_severity, clean_flags)
    return IncidentCreateOut(
        id=inc.id,
        public_code=inc.public_code,
        status=inc.status,
        duplicate=False,
        sms_packet=encoded["packet"],
        septet_count=encoded["septet_count"],
        fits_single_sms=encoded["fits_single_sms"],
        sms_uri_template=encoded["sms_uri_template"],
        notified_facilities_count=notified_count,
        routing=routing,
        created_at=iso_utc(inc.created_at) or "",
        twilio_status=twilio_status,
    )


@router.get("/triage/protocols")
def get_triage_protocols(lang: LanguageCode = Query("en")) -> dict:
    return get_protocols_for_lang(lang)


@router.post("/triage/evaluate")
def post_triage_evaluate(payload: TriageEvaluateIn) -> dict:
    return evaluate_triage_case(
        flags=payload.flags,
        mechanism=payload.mechanism,
        victim_count=payload.victim_count,
        lang=payload.lang,
    )


@router.get("/crash/config")
def get_crash_config() -> dict:
    return load_crash_config()


@router.get("/crash/replay-traces")
def get_crash_replay_traces() -> dict:
    return get_replay_bundle()


@router.get("/benchmarks")
def get_benchmarks() -> dict:
    eval_path = DATA_DIR / "eval_results.json"
    if eval_path.is_file():
        try:
            data = json.loads(eval_path.read_text(encoding="utf-8"))
        except ValueError:
            data = None
    else:
        data = None
    return {
        "available": data is not None,
        "results": data,
        "failure_matrix": RULE_02_FAILURE_MATRIX,
        "how_to_reproduce": "python scripts/run_evals.py",
    }
