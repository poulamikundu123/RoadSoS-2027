"""RBAC, verification workflow, reverify safety, and citizen isolation tests."""

from __future__ import annotations

from backend.tests.conftest import register_and_verify_facility


def test_health_starts_clean_empty_db(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert data["database_dialect"] == "sqlite"
    assert data["counts"]["facilities_total"] == 0
    assert data["counts"]["incidents_total"] == 0


def test_pending_facility_blocked_from_alerts_until_approved(client, admin_headers):
    reg = client.post(
        "/api/auth/register-facility",
        json={
            "email": "pending@hospital.local",
            "password": "Password123!",
            "contact_name": "Dr. Pending",
            "facility_name": "New Rural Hospital",
            "facility_type": "hospital",
            "trauma_tier": "chc",
            "has_24x7_er": True,
            "lat": 20.30,
            "lng": 85.82,
        },
    )
    assert reg.status_code == 201
    fac_data = reg.json()
    assert fac_data["user"]["facility"]["verification_status"] == "pending"
    headers = {"Authorization": f"Bearer {fac_data['access_token']}"}

    # Can view own status, CANNOT view any patient alerts or decode desk intake
    me = client.get("/api/facility/me", headers=headers)
    assert me.status_code == 200
    blocked = client.get("/api/facility/alerts", headers=headers)
    assert blocked.status_code == 403

    # Non-admin cannot self-approve
    fac_id = fac_data["user"]["facility_id"]
    self_approve = client.post(
        f"/api/admin/facilities/{fac_id}/decision",
        headers=headers,
        json={"decision": "approve", "reason": "trying to cheat"},
    )
    assert self_approve.status_code == 403

    # Admin approves -> immediately unlocked
    ok_approve = client.post(
        f"/api/admin/facilities/{fac_id}/decision",
        headers=admin_headers,
        json={"decision": "approve", "reason": "Verified license & address"},
    )
    assert ok_approve.status_code == 200
    assert ok_approve.json()["verification_status"] == "verified"

    alerts = client.get("/api/facility/alerts", headers=headers)
    assert alerts.status_code == 200


def test_tier_upgrade_keeps_current_tier_live_under_reverify(client, admin_headers):
    headers, fac = register_and_verify_facility(
        client,
        admin_headers,
        email="chc@local.test",
        facility_name="Block CHC",
        facility_type="chc",
        trauma_tier="chc",
        has_ct_scan=False,
        has_blood_bank=False,
    )
    # Request upgrade to Level 1
    up = client.patch(
        "/api/facility/me",
        headers=headers,
        json={"trauma_tier": "level_1"},
    )
    assert up.status_code == 200
    body = up.json()
    assert body["verification_status"] == "reverify"
    assert body["trauma_tier"] == "chc"  # Approved tier stays active!
    assert body["pending_trauma_tier"] == "level_1"

    # Still allowed to see alerts during reverify
    assert client.get("/api/facility/alerts", headers=headers).status_code == 200

    # Admin approves upgrade -> promotes pending_trauma_tier
    decided = client.post(
        f"/api/admin/facilities/{fac['id']}/decision",
        headers=admin_headers,
        json={"decision": "approve", "reason": "Confirmed trauma accreditation"},
    )
    assert decided.status_code == 200
    assert decided.json()["verification_status"] == "verified"
    assert decided.json()["trauma_tier"] == "level_1"
    assert decided.json()["pending_trauma_tier"] is None


def test_citizen_ice_profile_and_role_boundaries(client, admin_headers):
    c1 = client.post(
        "/api/auth/register-citizen",
        json={"email": "c1@local.test", "password": "Password123!", "full_name": "Citizen One", "phone": "+919900000001"},
    )
    assert c1.status_code == 201
    h1 = {"Authorization": f"Bearer {c1.json()['access_token']}"}

    put = client.put(
        "/api/citizen/profile",
        headers=h1,
        json={
            "blood_group": "O-",
            "allergies": "Penicillin",
            "chronic_conditions": "Asthma",
            "ice_contacts": [{"name": "Sibling", "phone": "+919900000002", "relation": "Brother"}],
        },
    )
    assert put.status_code == 200
    assert put.json()["blood_group"] == "O-"

    # Citizen cannot access admin or facility endpoints
    assert client.get("/api/admin/overview", headers=h1).status_code == 403
    assert client.get("/api/facility/alerts", headers=h1).status_code == 403

    # Audit logs require admin
    assert client.get("/api/admin/audit-logs", headers=admin_headers).status_code == 200
