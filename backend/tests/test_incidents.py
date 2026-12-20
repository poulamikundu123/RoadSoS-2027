"""End-to-end incident lifecycle: progressive privacy, accept race, SMS intake, eDAR, audit."""

from __future__ import annotations

from backend.tests.conftest import register_and_verify_facility


def test_progressive_privacy_atomic_accept_and_edar_export(client, admin_headers):
    h1, f1 = register_and_verify_facility(
        client,
        admin_headers,
        email="er1@local.test",
        facility_name="Trauma Hospital A",
        trauma_tier="level_1",
        lat=20.32,
        lng=85.82,
    )
    h2, f2 = register_and_verify_facility(
        client,
        admin_headers,
        email="er2@local.test",
        facility_name="Trauma Hospital B",
        trauma_tier="level_2",
        lat=20.34,
        lng=85.82,
    )
    h_bb, _ = register_and_verify_facility(
        client,
        admin_headers,
        email="bb@local.test",
        facility_name="District Blood Bank",
        facility_type="blood_bank",
        trauma_tier="none",
        has_24x7_er=False,
        has_ct_scan=False,
        has_blood_bank=True,
        lat=20.31,
        lng=85.83,
    )

    # Guest SOS with understated severity='MN' + critical flags -> auto-escalates to 'CR'
    sos = client.post(
        "/api/incidents",
        json={
            "lat": 20.2961,
            "lng": 85.8245,
            "severity": "MN",
            "mechanism": "2W",
            "flags": ["UNC", "BLD", "SPN"],
            "victim_count": 2,
            "blood_group": "O-",
            "allergies": "Penicillin",
            "chronic_conditions": "Diabetes",
            "victim_name": "Secret Victim Name",
            "reporter_phone": "+919876543210",
            "landmark_note": "Near KM 42 culvert",
        },
    )
    assert sos.status_code == 201, sos.text
    created = sos.json()
    inc_id = created["id"]
    assert created["fits_single_sms"] is True
    assert created["notified_facilities_count"] == 3  # Hospital A + B + Blood Bank (BLD flag)
    assert "RS27;CR;2W;" in created["sms_packet"]

    # Duplicate SOS within 120s returns existing record safely
    dup = client.post(
        "/api/incidents",
        json={
            "lat": 20.2961,
            "lng": 85.8245,
            "severity": "CR",
            "mechanism": "2W",
            "flags": ["UNC", "BLD", "SPN"],
        },
    )
    assert dup.status_code == 201
    assert dup.json()["duplicate"] is True
    assert dup.json()["id"] == inc_id

    # Different location within 60s hits quiet cooldown (NO CAPTCHA!)
    cool = client.post(
        "/api/incidents",
        json={"lat": 20.99, "lng": 85.99, "severity": "CR", "mechanism": "4W", "flags": ["UNC"]},
    )
    assert cool.status_code == 429

    # Pre-accept: Hospital A sees ANONYMIZED preview only (NO victim name/phone/allergies/exact GPS!)
    feed_a = client.get("/api/facility/alerts", headers=h1)
    assert feed_a.status_code == 200
    preview = feed_a.json()["alerts"][0]
    assert preview["privacy_scope"] == "anonymized"
    assert "victim_name" not in preview
    assert "reporter_phone" not in preview
    assert "allergies" not in preview
    assert preview["approx_lat"] == 20.3

    # Blood bank sees the BLD critical alert too
    assert client.get("/api/facility/alerts", headers=h_bb).json()["count"] == 1

    # Hospital A accepts -> unlocks full ICE + checklist
    acc_a = client.post(f"/api/facility/alerts/{inc_id}/accept", headers=h1)
    assert acc_a.status_code == 200
    full = acc_a.json()
    assert full["privacy_scope"] == "full"
    assert full["victim_name"] == "Secret Victim Name"
    assert full["allergies"] == "Penicillin"
    assert full["reporter_phone"] == "+919876543210"
    assert any(item["code"] == "BLOOD" for item in full["pre_arrival_checklist"])
    assert any(item["code"] == "SURGE" for item in full["pre_arrival_checklist"])

    # Hospital B tries to double-accept -> 409 Conflict!
    acc_b = client.post(f"/api/facility/alerts/{inc_id}/accept", headers=h2)
    assert acc_b.status_code == 409

    # Hospital B cannot export Hospital A's eDAR record -> 403
    assert client.get(f"/api/facility/alerts/{inc_id}/edar-export", headers=h2).status_code == 403

    # Invalid jump accepted -> arrived blocked with 409
    bad_jump = client.post(f"/api/facility/alerts/{inc_id}/status", headers=h1, json={"status": "arrived"})
    assert bad_jump.status_code == 409

    # Valid progression: bay_ready -> arrived
    assert client.post(f"/api/facility/alerts/{inc_id}/status", headers=h1, json={"status": "bay_ready"}).status_code == 200
    assert client.post(f"/api/facility/alerts/{inc_id}/status", headers=h1, json={"status": "arrived"}).status_code == 200

    # eDAR export works for owner
    edar = client.get(f"/api/facility/alerts/{inc_id}/edar-export", headers=h1)
    assert edar.status_code == 200
    assert edar.json()["schema_version"] == "roadsos-edar-draft-v1"
    assert edar.json()["medical_handoff"]["receiving_facility"] == "Trauma Hospital A"

    # Admin reassigns to Hospital B, closes, checks audit log & district bundle
    re = client.post(
        f"/api/admin/incidents/{inc_id}/assign",
        headers=admin_headers,
        json={"facility_id": f2["id"], "reason": "CT maintenance diversion"},
    )
    assert re.status_code == 200
    assert re.json()["assigned_facility_id"] == f2["id"]

    cl = client.post(
        f"/api/admin/incidents/{inc_id}/close",
        headers=admin_headers,
        json={"status": "resolved", "reason": "Patient stabilized and admitted"},
    )
    assert cl.status_code == 200
    assert cl.json()["status"] == "resolved"

    logs = client.get("/api/admin/audit-logs", headers=admin_headers).json()["logs"]
    actions = {entry["action"] for entry in logs}
    assert "admin_incident_assigned" in actions
    assert "admin_incident_resolved" in actions

    bundle = client.get("/api/admin/edar-bundle", headers=admin_headers)
    assert bundle.status_code == 200
    assert bundle.json()["count"] == 1


def test_facility_manual_sms_intake_and_triage_languages(client, admin_headers):
    h1, _ = register_and_verify_facility(
        client,
        admin_headers,
        email="desk@local.test",
        facility_name="Desk Hospital",
        trauma_tier="level_2",
    )
    raw_sms = "SOS! https://maps.google.com/?q=20.2961,85.8245 RS27;CR;2W;SPN,UNC;N1;BG:A+;A:NONE;1766146000"
    intake = client.post(
        "/api/facility/sms-intake",
        headers=h1,
        json={"raw_text": raw_sms, "create_incident": True, "auto_accept": True},
    )
    assert intake.status_code == 200
    data = intake.json()
    assert data["decoded"]["parsed"] is True
    assert data["incident"]["status"] == "accepted"
    assert data["incident"]["source_channel"] == "sms_decode"

    for lang in ("en", "hi", "or"):
        proto = client.get(f"/api/triage/protocols?lang={lang}")
        assert proto.status_code == 200
        assert proto.json()["lang"] == lang
        assert len(proto.json()["cards"]) >= 9

    ev = client.post(
        "/api/triage/evaluate",
        json={"flags": ["FRC"], "mechanism": "2W", "victim_count": 1, "lang": "or"},
    )
    assert ev.status_code == 200
    assert ev.json()["severity"] == "MD"
    assert any(c["flag_code"] == "HELMET_2W" for c in ev.json()["cards"])
