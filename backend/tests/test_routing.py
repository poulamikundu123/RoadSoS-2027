"""Capability-match routing, diverting reroute, and heuristic weather tests."""

from __future__ import annotations

from backend.tests.conftest import register_and_verify_facility


def test_capability_match_skips_under_equipped_phc_for_critical(client, admin_headers):
    # PHC is very close (~2 km) but lacks CT, blood bank, and definitive trauma tier
    register_and_verify_facility(
        client,
        admin_headers,
        email="phc@local.test",
        facility_name="Village PHC",
        facility_type="phc",
        trauma_tier="phc",
        has_24x7_er=True,
        has_ct_scan=False,
        has_blood_bank=False,
        lat=20.31,
        lng=85.82,
    )
    # Level-1 Trauma Center is farther (~9 km) but fully capable
    _, trauma = register_and_verify_facility(
        client,
        admin_headers,
        email="trauma@local.test",
        facility_name="Regional Trauma Center",
        facility_type="trauma_center",
        trauma_tier="level_1",
        has_24x7_er=True,
        has_ct_scan=True,
        has_blood_bank=True,
        lat=20.37,
        lng=85.82,
    )

    crit = client.post(
        "/api/routing/recommend",
        json={"lat": 20.2961, "lng": 85.82, "severity": "CR", "flags": ["UNC", "BLD"], "weather_context": "clear_day"},
    )
    assert crit.status_code == 200
    body = crit.json()
    assert body["nearest"]["name"] == "Village PHC"
    assert body["recommended"]["id"] == trauma["id"]
    assert body["secondary_transfer_avoided"] is True
    assert body["extra_eta_min"] > 0

    # Minor injury should route to the closest PHC (avoid crowding Level I)
    minor = client.post(
        "/api/routing/recommend",
        json={"lat": 20.2961, "lng": 85.82, "severity": "MN", "flags": [], "weather_context": "clear_day"},
    )
    assert minor.status_code == 200
    assert minor.json()["recommended"]["name"] == "Village PHC"
    assert minor.json()["secondary_transfer_avoided"] is False


def test_diverting_toggle_and_weather_multipliers(client, admin_headers):
    h1, f1 = register_and_verify_facility(
        client,
        admin_headers,
        email="t1@local.test",
        facility_name="Trauma One",
        trauma_tier="level_1",
        lat=20.33,
        lng=85.82,
    )
    _, f2 = register_and_verify_facility(
        client,
        admin_headers,
        email="t2@local.test",
        facility_name="Trauma Two",
        trauma_tier="level_2",
        lat=20.38,
        lng=85.82,
    )

    day = client.post(
        "/api/routing/recommend",
        json={"lat": 20.2961, "lng": 85.82, "severity": "CR", "flags": ["UNC"], "weather_context": "clear_day"},
    ).json()
    night_rain = client.post(
        "/api/routing/recommend",
        json={"lat": 20.2961, "lng": 85.82, "severity": "CR", "flags": ["UNC"], "weather_context": "night_rain"},
    ).json()
    assert day["recommended"]["id"] == f1["id"]
    assert night_rain["recommended"]["eta_min"] > day["recommended"]["eta_min"]

    # Trauma One toggles Diverting -> routing immediately selects Trauma Two
    div = client.patch("/api/facility/me", headers=h1, json={"is_accepting": False})
    assert div.status_code == 200
    after = client.post(
        "/api/routing/recommend",
        json={"lat": 20.2961, "lng": 85.82, "severity": "CR", "flags": ["UNC"], "weather_context": "clear_day"},
    ).json()
    assert after["recommended"]["id"] == f2["id"]
    assert after["diverting_skipped_count"] == 1


def test_empty_facilities_routing_is_graceful(client):
    r = client.post(
        "/api/routing/recommend",
        json={"lat": 20.2961, "lng": 85.82, "severity": "CR", "flags": ["BLD"]},
    )
    assert r.status_code == 200
    assert r.json()["recommended"] is None
    assert r.json()["nearest"] is None
