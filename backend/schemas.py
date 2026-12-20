"""Strict Pydantic v2 request/response schemas with progressive privacy separation.

Notice the distinct alert schemas:
- AlertAnonymizedOut: returned to facilities inside radius BEFORE accepting
- AlertAssignedOut:   returned ONLY to the accepting facility or SuperAdmin
"""

from __future__ import annotations

import re
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+?[0-9][0-9\-\s]{6,18}$")

RoleType = Literal["citizen", "facility", "admin"]
FacilityType = Literal[
    "trauma_center",
    "hospital",
    "chc",
    "phc",
    "blood_bank",
    "police",
    "fire",
    "ambulance_hub",
    "defibrillator",
]
TraumaTier = Literal["level_1", "level_2", "level_3", "district_hq", "chc", "phc", "none"]
VerificationStatus = Literal["pending", "verified", "reverify", "rejected", "revoked"]
DataSource = Literal["osm_public", "govt_public_list", "self_registered", "seed_demo"]
SeverityCode = Literal["CR", "MD", "MN"]
MechanismCode = Literal["2W", "4W", "HV", "PED", "OTH"]
IncidentStatus = Literal["reported", "accepted", "bay_ready", "arrived", "resolved", "false_alarm"]
SourceChannel = Literal["app_sos", "auto_crash", "sms_decode", "admin_108"]
WeatherContext = Literal["clear_day", "night", "rain", "night_rain"]
BloodGroup = Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-", "UNK"]
LanguageCode = Literal["en", "hi", "or"]


def _validate_email(val: str) -> str:
    cleaned = val.strip().lower()
    if not EMAIL_RE.match(cleaned):
        raise ValueError("Invalid email address format.")
    return cleaned


def _validate_optional_phone(val: Optional[str]) -> Optional[str]:
    if val is None:
        return None
    cleaned = val.strip()
    if not cleaned:
        return None
    if not PHONE_RE.match(cleaned):
        raise ValueError("Invalid phone number format.")
    return cleaned


def _validate_required_phone(val: str) -> str:
    cleaned = val.strip()
    if not PHONE_RE.match(cleaned):
        raise ValueError("Invalid phone number format.")
    return cleaned


# ── Auth & Users ──────────────────────────────────────────────────────────────

class CitizenRegisterIn(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=160)
    phone: Optional[str] = Field(default=None, max_length=40)

    _check_email = field_validator("email")(_validate_email)
    _check_phone = field_validator("phone")(_validate_optional_phone)


class FacilityRegisterIn(BaseModel):
    # Account
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    contact_name: str = Field(min_length=2, max_length=160)
    contact_phone: Optional[str] = Field(default=None, max_length=40)
    # Facility details (always starts verification_status='pending')
    facility_name: str = Field(min_length=2, max_length=200)
    facility_type: Literal["trauma_center", "hospital", "chc", "phc", "blood_bank"]
    trauma_tier: TraumaTier = "phc"
    has_24x7_er: bool = False
    has_ct_scan: bool = False
    has_blood_bank: bool = False
    service_radius_km: float = Field(default=25.0, ge=5.0, le=50.0)
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    facility_phone: Optional[str] = Field(default=None, max_length=40)
    address: str = Field(default="", max_length=300)

    _check_email = field_validator("email")(_validate_email)
    _check_cphone = field_validator("contact_phone")(_validate_optional_phone)
    _check_fphone = field_validator("facility_phone")(_validate_optional_phone)


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)

    _check_email = field_validator("email")(_validate_email)


class FacilityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    facility_type: FacilityType
    trauma_tier: TraumaTier
    pending_trauma_tier: Optional[TraumaTier] = None
    has_24x7_er: bool
    has_ct_scan: bool
    has_blood_bank: bool
    is_accepting: bool
    service_radius_km: float
    lat: float
    lng: float
    phone: Optional[str] = None
    address: str
    verification_status: VerificationStatus
    data_source: DataSource
    verified_at: Optional[str] = None
    status_updated_at: Optional[str] = None


class UserOut(BaseModel):
    id: int
    email: str
    role: RoleType
    full_name: str
    phone: Optional[str] = None
    facility_id: Optional[int] = None
    facility: Optional[FacilityOut] = None


class AuthResponseOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ── Citizen ICE Profile ───────────────────────────────────────────────────────

class ICEContact(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    phone: str = Field(min_length=7, max_length=40)
    relation: str = Field(default="", max_length=60)

    _check_phone = field_validator("phone")(_validate_required_phone)


class CitizenProfileIn(BaseModel):
    blood_group: BloodGroup = "UNK"
    allergies: str = Field(default="", max_length=300)
    chronic_conditions: str = Field(default="", max_length=300)
    ice_contacts: list[ICEContact] = Field(default_factory=list, max_length=5)


class CitizenProfileOut(CitizenProfileIn):
    updated_at: Optional[str] = None


# ── SMS Codec ─────────────────────────────────────────────────────────────────

class SMSEncodeIn(BaseModel):
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    severity: SeverityCode = "CR"
    mechanism: MechanismCode = "2W"
    flags: list[str] = Field(default_factory=list, max_length=12)
    victim_count: int = Field(default=1, ge=1, le=99)
    blood_group: BloodGroup = "UNK"
    allergy: str = Field(default="", max_length=40)
    landmark: str = Field(default="", max_length=40)
    timestamp: Optional[int] = None


class SMSEncodeOut(BaseModel):
    packet: str
    septet_count: int
    max_septets: int = 160
    fits_single_sms: bool
    sms_uri_template: str
    truncated_fields: list[str] = Field(default_factory=list)


class SMSDecodeIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class SMSDecodeOut(BaseModel):
    parsed: bool
    raw_text: str
    lat: Optional[float] = None
    lng: Optional[float] = None
    severity: Optional[SeverityCode] = None
    mechanism: Optional[MechanismCode] = None
    flags: list[str] = Field(default_factory=list)
    victim_count: Optional[int] = None
    blood_group: Optional[str] = None
    allergy: Optional[str] = None
    landmark: Optional[str] = None
    timestamp: Optional[int] = None
    checklist: list[dict] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


# ── Routing ───────────────────────────────────────────────────────────────────

class RoutingRecommendIn(BaseModel):
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    severity: SeverityCode = "CR"
    flags: list[str] = Field(default_factory=list, max_length=12)
    weather_context: WeatherContext = "clear_day"
    offline: bool = False


class TriageEvaluateIn(BaseModel):
    flags: list[str] = Field(default_factory=list, max_length=12)
    mechanism: MechanismCode = "2W"
    victim_count: int = Field(default=1, ge=1, le=99)
    lang: LanguageCode = "en"


# ── Incidents & Progressive Privacy Alerts ────────────────────────────────────

class IncidentCreateIn(BaseModel):
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    severity: SeverityCode = "CR"
    mechanism: MechanismCode = "2W"
    flags: list[str] = Field(default_factory=list, max_length=12)
    victim_count: int = Field(default=1, ge=1, le=99)
    source_channel: Literal["app_sos", "auto_crash", "sms_decode"] = "app_sos"
    blood_group: BloodGroup = "UNK"
    allergies: str = Field(default="", max_length=300)
    chronic_conditions: str = Field(default="", max_length=300)
    victim_name: str = Field(default="", max_length=160)
    reporter_phone: Optional[str] = Field(default=None, max_length=40)
    landmark_note: str = Field(default="", max_length=200)
    weather_context: WeatherContext = "clear_day"

    _check_phone = field_validator("reporter_phone")(_validate_optional_phone)


class IncidentEventOut(BaseModel):
    id: int
    actor_role: str
    event_type: str
    note: str
    created_at: str


class AlertAnonymizedOut(BaseModel):
    """Returned to verified facilities in radius BEFORE accepting (privacy layer)."""

    privacy_scope: Literal["anonymized"] = "anonymized"
    id: int
    public_code: str
    source_channel: SourceChannel
    status: IncidentStatus
    severity: SeverityCode
    mechanism: MechanismCode
    flags: list[str]
    victim_count: int
    blood_group: str
    weather_context: WeatherContext
    distance_km: float
    eta_min: float
    eta_source: str
    approx_lat: float
    approx_lng: float
    is_recommended: bool = False
    is_assigned_to_me: bool = False
    is_claimed_by_other: bool = False
    created_at: str


class AlertAssignedOut(BaseModel):
    """Returned ONLY to the accepting facility or SuperAdmin (full ICE unlocked)."""

    privacy_scope: Literal["full"] = "full"
    id: int
    public_code: str
    source_channel: SourceChannel
    status: IncidentStatus
    severity: SeverityCode
    mechanism: MechanismCode
    flags: list[str]
    victim_count: int
    blood_group: str
    allergies: str
    chronic_conditions: str
    victim_name: str
    reporter_phone: str
    landmark_note: str
    sms_packet: str
    lat: float
    lng: float
    distance_km: Optional[float] = None
    eta_min: Optional[float] = None
    eta_source: Optional[str] = None
    weather_context: WeatherContext
    recommended_facility_id: Optional[int] = None
    nearest_facility_id: Optional[int] = None
    assigned_facility_id: Optional[int] = None
    secondary_transfer_avoided: bool
    pre_arrival_checklist: list[dict]
    events: list[IncidentEventOut] = Field(default_factory=list)
    created_at: str
    accepted_at: Optional[str] = None
    bay_ready_at: Optional[str] = None
    arrived_at: Optional[str] = None
    resolved_at: Optional[str] = None


class IncidentCreateOut(BaseModel):
    id: int
    public_code: str
    status: IncidentStatus
    duplicate: bool = False
    sms_packet: str
    septet_count: int
    fits_single_sms: bool
    sms_uri_template: str
    notified_facilities_count: int
    routing: dict
    created_at: str
    twilio_status: Optional[str] = None


class FacilityUpdateIn(BaseModel):
    is_accepting: Optional[bool] = None
    service_radius_km: Optional[float] = Field(default=None, ge=5.0, le=50.0)
    trauma_tier: Optional[TraumaTier] = None
    has_24x7_er: Optional[bool] = None
    has_ct_scan: Optional[bool] = None
    has_blood_bank: Optional[bool] = None
    phone: Optional[str] = Field(default=None, max_length=40)
    address: Optional[str] = Field(default=None, max_length=300)

    _check_phone = field_validator("phone")(_validate_optional_phone)


class FacilityStatusAdvanceIn(BaseModel):
    status: Literal["bay_ready", "arrived"]
    note: str = Field(default="", max_length=300)


class FacilitySMSIntakeIn(BaseModel):
    raw_text: str = Field(min_length=1, max_length=1000)
    create_incident: bool = False
    auto_accept: bool = False


# ── SuperAdmin ────────────────────────────────────────────────────────────────

class AdminFacilityCreateIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    facility_type: FacilityType
    trauma_tier: TraumaTier = "none"
    has_24x7_er: bool = False
    has_ct_scan: bool = False
    has_blood_bank: bool = False
    is_accepting: bool = True
    service_radius_km: float = Field(default=25.0, ge=5.0, le=50.0)
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    phone: Optional[str] = Field(default=None, max_length=40)
    address: str = Field(default="", max_length=300)
    data_source: DataSource = "govt_public_list"
    verification_status: VerificationStatus = "verified"

    _check_phone = field_validator("phone")(_validate_optional_phone)


class AdminFacilityUpdateIn(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    facility_type: Optional[FacilityType] = None
    trauma_tier: Optional[TraumaTier] = None
    has_24x7_er: Optional[bool] = None
    has_ct_scan: Optional[bool] = None
    has_blood_bank: Optional[bool] = None
    is_accepting: Optional[bool] = None
    service_radius_km: Optional[float] = Field(default=None, ge=5.0, le=50.0)
    lat: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    lng: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    phone: Optional[str] = Field(default=None, max_length=40)
    address: Optional[str] = Field(default=None, max_length=300)
    data_source: Optional[DataSource] = None
    reason: str = Field(min_length=3, max_length=400)

    _check_phone = field_validator("phone")(_validate_optional_phone)


class AdminFacilityDecisionIn(BaseModel):
    decision: Literal["approve", "reject", "revoke"]
    trauma_tier: Optional[TraumaTier] = None
    reason: str = Field(min_length=3, max_length=400)


class AdminIncidentCreateIn(IncidentCreateIn):
    reason: str = Field(default="Manual 108 dispatcher entry", min_length=3, max_length=400)
    assign_facility_id: Optional[int] = None


class AdminIncidentAssignIn(BaseModel):
    facility_id: int
    reason: str = Field(min_length=3, max_length=400)


class AdminIncidentCloseIn(BaseModel):
    status: Literal["resolved", "false_alarm"]
    reason: str = Field(min_length=3, max_length=400)


class AuditLogOut(BaseModel):
    id: int
    actor_user_id: Optional[int] = None
    actor_role: str
    action: str
    target_type: str
    target_id: int
    reason: str
    payload: dict
    created_at: str
