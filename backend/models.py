"""SQLAlchemy 2.0 ORM models for RoadSoS (3-role RBAC, Golden-Hour relay)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso_utc(dt: Optional[datetime]) -> Optional[str]:
    """Format datetime as ISO-8601 UTC string ending in 'Z' (handles SQLite naive reads)."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat().replace("+00:00", "Z")


VALID_ROLES = ("citizen", "facility", "admin")
VALID_FACILITY_TYPES = (
    "trauma_center",
    "hospital",
    "chc",
    "phc",
    "blood_bank",
    "police",
    "fire",
    "ambulance_hub",
    "defibrillator",
)
VALID_TRAUMA_TIERS = (
    "level_1",
    "level_2",
    "level_3",
    "district_hq",
    "chc",
    "phc",
    "none",
)
VALID_VERIFICATION_STATUSES = ("pending", "verified", "reverify", "rejected", "revoked")
VALID_DATA_SOURCES = ("osm_public", "govt_public_list", "self_registered", "seed_demo")
VALID_SEVERITIES = ("CR", "MD", "MN")
VALID_MECHANISMS = ("2W", "4W", "HV", "PED", "OTH")
VALID_INCIDENT_STATUSES = (
    "reported",
    "accepted",
    "bay_ready",
    "arrived",
    "resolved",
    "false_alarm",
)
VALID_SOURCE_CHANNELS = ("app_sos", "auto_crash", "sms_decode", "admin_108")
VALID_WEATHER_CONTEXTS = ("clear_day", "night", "rain", "night_rain")


class Facility(Base):
    """Emergency facility (trauma center, hospital, CHC, PHC, blood bank, responder)."""

    __tablename__ = "facilities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    facility_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)

    # Four verifiable static capability flags
    trauma_tier: Mapped[str] = mapped_column(String(30), nullable=False, default="none")
    pending_trauma_tier: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    has_24x7_er: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_ct_scan: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_blood_bank: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # Live status controlled by verified facility desk (overridable by admin)
    is_accepting: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    service_radius_km: Mapped[float] = mapped_column(Float, nullable=False, default=25.0)

    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    address: Mapped[str] = mapped_column(String(300), nullable=False, default="")

    verification_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending", index=True
    )
    data_source: Mapped[str] = mapped_column(
        String(30), nullable=False, default="self_registered"
    )
    verified_by: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL", use_alter=True, name="fk_facilities_verified_by"), nullable=True
    )
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    __table_args__ = (
        CheckConstraint(
            "facility_type IN ('trauma_center','hospital','chc','phc','blood_bank','police','fire','ambulance_hub','defibrillator')",
            name="ck_facilities_type",
        ),
        CheckConstraint(
            "trauma_tier IN ('level_1','level_2','level_3','district_hq','chc','phc','none')",
            name="ck_facilities_trauma_tier",
        ),
        CheckConstraint(
            "verification_status IN ('pending','verified','reverify','rejected','revoked')",
            name="ck_facilities_verification",
        ),
        CheckConstraint(
            "data_source IN ('osm_public','govt_public_list','self_registered','seed_demo')",
            name="ck_facilities_data_source",
        ),
        CheckConstraint("lat >= -90 AND lat <= 90", name="ck_facilities_lat"),
        CheckConstraint("lng >= -180 AND lng <= 180", name="ck_facilities_lng"),
        CheckConstraint("service_radius_km >= 5 AND service_radius_km <= 50", name="ck_facilities_radius"),
        Index("idx_facilities_lat_lng", "lat", "lng"),
        Index("idx_facilities_verified_accepting", "verification_status", "is_accepting"),
    )


class User(Base):
    """Account table supporting 3 roles: citizen, facility, admin."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    facility_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("facilities.id", ondelete="SET NULL"), nullable=True, index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    facility: Mapped[Optional[Facility]] = relationship(
        "Facility", foreign_keys=[facility_id], lazy="joined"
    )
    citizen_profile: Mapped[Optional["CitizenProfile"]] = relationship(
        "CitizenProfile", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint("role IN ('citizen','facility','admin')", name="ck_users_role"),
    )


class CitizenProfile(Base):
    """Optional medical ICE card synced for logged-in citizen accounts."""

    __tablename__ = "citizen_profiles"

    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    blood_group: Mapped[str] = mapped_column(String(8), nullable=False, default="UNK")
    allergies: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    chronic_conditions: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    ice_contacts_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    user: Mapped[User] = relationship("User", back_populates="citizen_profile")


class Incident(Base):
    """Crash / SOS alert flowing through Citizen → Facility Desk → SuperAdmin."""

    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    public_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    reporter_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # SHA-256 hash of guest client IP/header key (never raw IP) for cooldown/duplicate checks
    reporter_client_key: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    source_channel: Mapped[str] = mapped_column(String(20), nullable=False, default="app_sos")

    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    severity: Mapped[str] = mapped_column(String(4), nullable=False, index=True)
    mechanism: Mapped[str] = mapped_column(String(4), nullable=False, default="OTH")
    flags_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    victim_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    # Medical / ICE details (name, phone, allergies, conditions masked pre-accept!)
    blood_group: Mapped[str] = mapped_column(String(8), nullable=False, default="UNK")
    allergies: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    chronic_conditions: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    victim_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    reporter_phone: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    landmark_note: Mapped[str] = mapped_column(String(200), nullable=False, default="")

    sms_packet: Mapped[str] = mapped_column(String(200), nullable=False)
    recommended_facility_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("facilities.id", ondelete="SET NULL"), nullable=True
    )
    nearest_facility_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("facilities.id", ondelete="SET NULL"), nullable=True
    )
    assigned_facility_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("facilities.id", ondelete="SET NULL"), nullable=True, index=True
    )
    secondary_transfer_avoided: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="reported", index=True
    )
    weather_context: Mapped[str] = mapped_column(String(20), nullable=False, default="clear_day")

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
    accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    bay_ready_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    arrived_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    events: Mapped[list["IncidentEvent"]] = relationship(
        "IncidentEvent",
        back_populates="incident",
        cascade="all, delete-orphan",
        order_by="IncidentEvent.created_at.asc(), IncidentEvent.id.asc()",
    )

    __table_args__ = (
        CheckConstraint("severity IN ('CR','MD','MN')", name="ck_incidents_severity"),
        CheckConstraint("mechanism IN ('2W','4W','HV','PED','OTH')", name="ck_incidents_mechanism"),
        CheckConstraint(
            "status IN ('reported','accepted','bay_ready','arrived','resolved','false_alarm')",
            name="ck_incidents_status",
        ),
        CheckConstraint(
            "source_channel IN ('app_sos','auto_crash','sms_decode','admin_108')",
            name="ck_incidents_channel",
        ),
        CheckConstraint(
            "weather_context IN ('clear_day','night','rain','night_rain')",
            name="ck_incidents_weather",
        ),
        CheckConstraint("victim_count >= 1 AND victim_count <= 99", name="ck_incidents_victims"),
        CheckConstraint("lat >= -90 AND lat <= 90", name="ck_incidents_lat"),
        CheckConstraint("lng >= -180 AND lng <= 180", name="ck_incidents_lng"),
        Index("idx_incidents_status_created", "status", "created_at"),
    )


class IncidentEvent(Base):
    """Append-only Golden-Hour lifecycle timeline per incident."""

    __tablename__ = "incident_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    incident_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    actor_role: Mapped[str] = mapped_column(String(20), nullable=False, default="guest")
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    note: Mapped[str] = mapped_column(String(400), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    incident: Mapped[Incident] = relationship("Incident", back_populates="events")


class AuditLog(Base):
    """Immutable governance log for admin decisions, overrides, and tier changes."""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    actor_role: Mapped[str] = mapped_column(String(20), nullable=False)
    action: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    target_type: Mapped[str] = mapped_column(String(40), nullable=False)
    target_id: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(400), nullable=False, default="")
    payload_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )


class RouteCache(Base):
    """Caches optional OSRM road polylines to minimize calls and support offline reuse."""

    __tablename__ = "route_cache"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    start_key: Mapped[str] = mapped_column(String(32), nullable=False)
    end_key: Mapped[str] = mapped_column(String(32), nullable=False)
    geometry_json: Mapped[str] = mapped_column(Text, nullable=False)
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    eta_min: Mapped[float] = mapped_column(Float, nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="osrm")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    __table_args__ = (
        UniqueConstraint("start_key", "end_key", name="uq_route_cache_endpoints"),
    )
