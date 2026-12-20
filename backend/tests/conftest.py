"""Shared pytest fixtures using an isolated temp SQLite database per test."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend.auth import hash_password
from backend.db import Base, build_engine, get_db
from backend.main import app
from backend.models import User
from backend.services.abuse import rate_limiter


@pytest.fixture()
def db_session_factory(tmp_path):
    db_file = tmp_path / "test_roadsos.db"
    test_engine = build_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=test_engine)
    TestingSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, future=True)
    try:
        yield TestingSession
    finally:
        test_engine.dispose()


@pytest.fixture()
def client(db_session_factory):
    rate_limiter.reset()

    def _override_get_db():
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()
    rate_limiter.reset()


@pytest.fixture()
def admin_headers(client, db_session_factory):
    with db_session_factory() as db:
        db.add(
            User(
                email="admin@roadsos.local",
                password_hash=hash_password("AdminPass123!"),
                role="admin",
                full_name="Test District Coordinator",
            )
        )
        db.commit()
    resp = client.post(
        "/api/auth/login",
        json={"email": "admin@roadsos.local", "password": "AdminPass123!"},
    )
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def register_and_verify_facility(
    client: TestClient,
    admin_headers: dict,
    *,
    email: str,
    facility_name: str,
    facility_type: str = "trauma_center",
    trauma_tier: str = "level_1",
    has_24x7_er: bool = True,
    has_ct_scan: bool = True,
    has_blood_bank: bool = True,
    service_radius_km: float = 30.0,
    lat: float = 20.2961,
    lng: float = 85.8245,
) -> tuple[dict, dict]:
    resp = client.post(
        "/api/auth/register-facility",
        json={
            "email": email,
            "password": "FacilityPass123!",
            "contact_name": "ER Desk Officer",
            "contact_phone": "+919800000001",
            "facility_name": facility_name,
            "facility_type": facility_type,
            "trauma_tier": trauma_tier,
            "has_24x7_er": has_24x7_er,
            "has_ct_scan": has_ct_scan,
            "has_blood_bank": has_blood_bank,
            "service_radius_km": service_radius_km,
            "lat": lat,
            "lng": lng,
            "facility_phone": "+916742000000",
            "address": "Test Highway Junction",
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    fac_id = data["user"]["facility_id"]
    headers = {"Authorization": f"Bearer {data['access_token']}"}
    approve = client.post(
        f"/api/admin/facilities/{fac_id}/decision",
        headers=admin_headers,
        json={"decision": "approve", "reason": "Verified test facility"},
    )
    assert approve.status_code == 200, approve.text
    return headers, approve.json()
