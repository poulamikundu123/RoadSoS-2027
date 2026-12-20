"""Optional database initializer / loader — contains NO hardcoded corridor seed data.

Usage:
  python -m backend.seed                     # Ensures schema exists cleanly
  python -m backend.seed --bootstrap-admin     # Creates admin from ADMIN_EMAIL/ADMIN_PASSWORD env vars
  python -m backend.seed --bootstrap-facility  # Links/creates verified hospital user from FACILITY_* env vars
  python -m backend.seed --facilities path     # Loads verified/draft facilities JSON when ready later
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from sqlalchemy import func, select

from backend.auth import hash_password
from backend.config import settings  # noqa: F401  # Ensures backend/.env is loaded
from backend.db import SessionLocal, init_db
from backend.models import Facility, User, utcnow


def bootstrap_admin(email: str, password: str, full_name: str) -> None:
    email_norm = email.strip().lower()
    if len(password) < 8:
        raise SystemExit("ADMIN_PASSWORD must be at least 8 characters.")
    with SessionLocal() as db:
        existing = db.scalar(select(User).where(User.email == email_norm))
        if existing is not None:
            print(f"[seed] Admin account already exists: {email_norm} (role={existing.role})")
            return
        db.add(
            User(
                email=email_norm,
                password_hash=hash_password(password),
                role="admin",
                full_name=full_name.strip() or "District Road Safety Coordinator",
            )
        )
        db.commit()
        print(f"[seed] Created admin account: {email_norm}")


def bootstrap_facility(
    email: str,
    password: str,
    facility_name: str,
    contact_name: str,
    contact_phone: str | None = None,
) -> None:
    email_norm = email.strip().lower()
    if len(password) < 8:
        raise SystemExit("FACILITY_PASSWORD must be at least 8 characters.")
    if not facility_name.strip():
        raise SystemExit("FACILITY_NAME is required for --bootstrap-facility.")
    with SessionLocal() as db:
        existing_user = db.scalar(select(User).where(User.email == email_norm))
        if existing_user is not None:
            print(
                f"[seed] Facility account already exists: {email_norm} "
                f"(role={existing_user.role}, facility_id={existing_user.facility_id})"
            )
            return
        facility = db.scalar(
            select(Facility).where(func.lower(Facility.name) == facility_name.strip().lower())
        )
        if facility is None:
            raise SystemExit(
                f"[seed] Facility '{facility_name}' not found in DB. "
                "Load facilities first with --facilities backend/data/facilities_seed.json."
            )
        db.add(
            User(
                email=email_norm,
                password_hash=hash_password(password),
                role="facility",
                full_name=contact_name.strip() or f"{facility.name} Desk",
                phone=contact_phone or None,
                facility_id=facility.id,
            )
        )
        db.commit()
        print(
            f"[seed] Created facility account: {email_norm} "
            f"-> {facility.name} (id={facility.id}, status={facility.verification_status})"
        )


def load_facilities_json(json_path: Path) -> None:
    if not json_path.is_file():
        raise SystemExit(f"[seed] File not found: {json_path}")
    records = json.loads(json_path.read_text(encoding="utf-8"))
    if not isinstance(records, list):
        raise SystemExit("[seed] Expected a JSON list of facility objects.")

    added = 0
    skipped = 0
    now = utcnow()
    with SessionLocal() as db:
        for item in records:
            exists = db.scalar(
                select(Facility).where(
                    Facility.name == item["name"],
                    Facility.lat == float(item["lat"]),
                    Facility.lng == float(item["lng"]),
                )
            )
            if exists:
                skipped += 1
                continue
            status = item.get("verification_status", "verified")
            db.add(
                Facility(
                    name=item["name"],
                    facility_type=item["facility_type"],
                    trauma_tier=item.get("trauma_tier", "none"),
                    has_24x7_er=bool(item.get("has_24x7_er", False)),
                    has_ct_scan=bool(item.get("has_ct_scan", False)),
                    has_blood_bank=bool(item.get("has_blood_bank", False)),
                    is_accepting=bool(item.get("is_accepting", True)),
                    service_radius_km=float(item.get("service_radius_km", 25.0)),
                    lat=float(item["lat"]),
                    lng=float(item["lng"]),
                    phone=item.get("phone"),
                    address=item.get("address", ""),
                    verification_status=status,
                    data_source=item.get("data_source", "osm_public"),
                    verified_at=now if status == "verified" else None,
                    status_updated_at=now,
                )
            )
            added += 1
        db.commit()
    print(f"[seed] Facilities loaded: added={added}, skipped_existing={skipped}")


def main() -> None:
    parser = argparse.ArgumentParser(description="RoadSoS DB bootstrap utility (no built-in corridor data).")
    parser.add_argument("--bootstrap-admin", action="store_true", help="Create admin from ADMIN_EMAIL/ADMIN_PASSWORD env vars.")
    parser.add_argument("--bootstrap-facility", action="store_true", help="Create facility login linked to FACILITY_NAME from FACILITY_* env vars.")
    parser.add_argument("--facilities", type=str, default=None, help="Optional path to facilities JSON file.")
    args = parser.parse_args()

    init_db()
    print("[seed] Database schema initialized.")

    if args.facilities:
        load_facilities_json(Path(args.facilities))

    if args.bootstrap_admin:
        email = os.getenv("ADMIN_EMAIL", "").strip()
        password = os.getenv("ADMIN_PASSWORD", "")
        name = os.getenv("ADMIN_NAME", "District Road Safety Coordinator")
        if not email or not password:
            raise SystemExit("[seed] Set ADMIN_EMAIL and ADMIN_PASSWORD environment variables first.")
        bootstrap_admin(email, password, name)

    if args.bootstrap_facility:
        email = os.getenv("FACILITY_EMAIL", "").strip()
        password = os.getenv("FACILITY_PASSWORD", "")
        fac_name = os.getenv("FACILITY_NAME", "").strip()
        contact_name = os.getenv("FACILITY_CONTACT_NAME", "").strip()
        contact_phone = os.getenv("FACILITY_PHONE", "").strip() or None
        if not email or not password or not fac_name:
            raise SystemExit(
                "[seed] Set FACILITY_EMAIL, FACILITY_PASSWORD, and FACILITY_NAME environment variables first."
            )
        bootstrap_facility(email, password, fac_name, contact_name, contact_phone)


if __name__ == "__main__":
    main()
