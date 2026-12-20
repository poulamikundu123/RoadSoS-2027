"""Unit & API tests for the 160-septet GSM-7 SMS codec."""

from __future__ import annotations

from backend.services.sms_codec import (
    GSM7_EXT_CHARS,
    MAX_GSM7_SEPTETS,
    decode_sms_packet,
    encode_sms_packet,
    gsm7_septet_count,
)


def test_reference_packet_exact_92_septets():
    enc = encode_sms_packet(
        lat=20.2961,
        lng=85.8245,
        severity="CR",
        mechanism="2W",
        flags=["UNC", "BLD"],
        victim_count=2,
        blood_group="O+",
        allergy="penicillin",
        timestamp=1766146000,
    )
    assert enc["packet"] == (
        "SOS! https://maps.google.com/?q=20.2961,85.8245 "
        "RS27;CR;2W;UNC,BLD;N2;BG:O+;A:PCN;1766146000"
    )
    assert enc["septet_count"] == 92
    assert enc["fits_single_sms"] is True
    assert not any(c in GSM7_EXT_CHARS for c in enc["packet"])

    dec = decode_sms_packet(enc["packet"])
    assert dec["parsed"] is True
    assert dec["lat"] == 20.2961
    assert dec["lng"] == 85.8245
    assert dec["severity"] == "CR"
    assert dec["mechanism"] == "2W"
    assert dec["flags"] == ["UNC", "BLD"]
    assert dec["victim_count"] == 2
    assert dec["blood_group"] == "O+"
    assert dec["allergy"] == "Penicillin"
    assert dec["timestamp"] == 1766146000


def test_overflow_fields_truncate_to_single_sms():
    enc = encode_sms_packet(
        lat=20.1234,
        lng=85.9876,
        severity="CR",
        mechanism="HV",
        flags=["UNC", "NBR", "BLD", "SPN", "BRN", "FRC", "TRP", "FIR", "CHD"],
        victim_count=15,
        blood_group="AB-",
        allergy="sulfonamide, penicillin, latex, ibuprofen, severe reaction",
        landmark="Near Old Banyan Tree Toll Plaza Crossing Exit 4",
        timestamp=1766146000,
    )
    septets, pure = gsm7_septet_count(enc["packet"])
    assert pure is True
    assert septets <= MAX_GSM7_SEPTETS
    assert enc["fits_single_sms"] is True
    dec = decode_sms_packet(enc["packet"])
    assert dec["parsed"] is True
    assert dec["victim_count"] == 10  # N9+ sentinel


def test_unicode_and_extension_chars_stripped():
    enc = encode_sms_packet(
        lat=22.5726,
        lng=88.3639,
        severity="MD",
        mechanism="PED",
        flags=["FRC"],
        victim_count=1,
        blood_group="B+",
        allergy="aspirin | {bad} 😀",
        landmark="रेलवे पुल ~ [gate]",
        timestamp=1766146000,
    )
    septets, pure = gsm7_septet_count(enc["packet"])
    assert pure is True
    assert septets <= MAX_GSM7_SEPTETS
    assert not any(c in GSM7_EXT_CHARS for c in enc["packet"])


def test_malformed_and_truncated_sms_safe_fallback():
    bad = decode_sms_packet("Hello, please call me back ASAP")
    assert bad["parsed"] is False
    assert bad["raw_text"] == "Hello, please call me back ASAP"
    assert bad["warnings"]

    trunc = decode_sms_packet("SOS! RS27;CR;2W")
    assert trunc["parsed"] is False
    assert any("Truncated" in w for w in trunc["warnings"])


def test_sms_api_roundtrip(client):
    enc = client.post(
        "/api/sms/encode",
        json={
            "lat": 20.2961,
            "lng": 85.8245,
            "severity": "CR",
            "mechanism": "2W",
            "flags": ["SPN", "BLD"],
            "victim_count": 1,
            "blood_group": "O-",
            "allergy": "sulfa",
        },
    )
    assert enc.status_code == 200
    body = enc.json()
    assert body["fits_single_sms"] is True
    assert body["sms_uri_template"].startswith("sms:?body=")

    dec = client.post("/api/sms/decode", json={"text": body["packet"]})
    assert dec.status_code == 200
    d = dec.json()
    assert d["parsed"] is True
    assert d["blood_group"] == "O-"
    assert d["allergy"] == "Sulfa"
    assert any(item["code"] == "BLOOD" for item in d["checklist"])
