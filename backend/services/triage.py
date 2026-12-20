"""Deterministic offline trauma triage, ER pre-arrival checklist & eDAR mapper.

Safety principle: zero network, zero LLM hallucination risk in emergencies.
Protocols are aligned to publicly available WHO Basic Emergency Care / ICRC /
Indian Red Cross first-aid principles (credited in data/triage_protocols.json).
"""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Optional

from backend.config import DATA_DIR
from backend.models import Facility, Incident, iso_utc
from backend.services.sms_codec import VALID_FLAGS

CRITICAL_FLAGS = {"UNC", "NBR", "BLD", "SPN", "TRP", "FIR", "CHD"}
MODERATE_FLAGS = {"FRC", "BRN"}


@lru_cache(maxsize=1)
def load_triage_protocols() -> dict:
    path = DATA_DIR / "triage_protocols.json"
    return json.loads(path.read_text(encoding="utf-8"))


def get_protocols_for_lang(lang: str = "en") -> dict:
    data = load_triage_protocols()
    code = lang.lower() if lang.lower() in ("en", "hi", "or") else "en"
    return {
        "version": data["version"],
        "sources": data["sources"],
        "disclaimer": data["disclaimer"][code],
        "lang": code,
        "emergency_numbers": data["emergency_numbers"],
        "ui_labels": data["ui_labels"][code],
        "cards": [
            {
                "id": card["id"],
                "flag_code": card["flag_code"],
                "severity_floor": card["severity_floor"],
                "title": card["title"][code],
                "steps": card["steps"][code],
                "do_not": card["do_not"][code],
                "call_note": card["call_note"][code],
            }
            for card in data["cards"]
        ],
    }


def classify_severity(flags: list[str], victim_count: int = 1) -> str:
    """Apply highest-matching START/ABC rule; default conservative when unsure."""
    norm = {str(f).strip().upper() for f in flags if str(f).strip().upper() in VALID_FLAGS}
    if victim_count >= 2 or (norm & CRITICAL_FLAGS):
        return "CR"
    if norm & MODERATE_FLAGS:
        return "MD"
    return "MN"


def evaluate_triage_case(
    flags: list[str],
    mechanism: str = "2W",
    victim_count: int = 1,
    lang: str = "en",
) -> dict:
    """Return deterministic severity + ordered guidance cards for testing & API."""
    norm_flags = [f for f in dict.fromkeys(str(x).strip().upper() for x in flags) if f in VALID_FLAGS]
    severity = classify_severity(norm_flags, victim_count)
    bundle = get_protocols_for_lang(lang)
    selected_cards = []
    # Always prioritize scene fire safety, breathing/unconscious, bleeding, 2W helmet/spine
    priority_order = ["FIR", "NBR", "UNC", "BLD", "SPN", "TRP", "CHD", "BRN", "FRC"]
    card_by_flag = {c["flag_code"]: c for c in bundle["cards"]}

    for code in priority_order:
        if code in norm_flags and code in card_by_flag:
            selected_cards.append(card_by_flag[code])
    if mechanism == "2W" and "SPN" not in norm_flags and "HELMET_2W" in card_by_flag:
        selected_cards.append(card_by_flag["HELMET_2W"])
    if not selected_cards and "GENERAL_MINOR" in card_by_flag:
        selected_cards.append(card_by_flag["GENERAL_MINOR"])

    return {
        "severity": severity,
        "severity_label": {"CR": "CRITICAL", "MD": "MODERATE", "MN": "MINOR"}[severity],
        "lang": bundle["lang"],
        "cards": selected_cards,
        "emergency_numbers": bundle["emergency_numbers"],
        "disclaimer": bundle["disclaimer"],
    }


def build_pre_arrival_checklist(
    severity: str,
    mechanism: str,
    flags: list[str],
    victim_count: int = 1,
    blood_group: str = "UNK",
) -> list[dict]:
    """Generate actionable trauma bay prep tasks for the receiving Facility Desk."""
    norm = {str(f).strip().upper() for f in flags}
    items: list[dict] = []

    if severity == "CR":
        items.append({"code": "BAY", "priority": "high", "task": "Reserve Resuscitation / Trauma Bay #1 immediately."})
    if "FIR" in norm:
        items.append({"code": "DECON", "priority": "high", "task": "Prepare burn/smoke inhalation decontamination & oxygen."})
    if "NBR" in norm or "UNC" in norm:
        items.append({"code": "AIRWAY", "priority": "high", "task": "Stage airway kit, BVM, suction, intubation tray & rapid CT slot."})
    if "BLD" in norm:
        bg_note = f"Patient BG: {blood_group}." if blood_group and blood_group != "UNK" else "Blood group unknown — prep O-negative."
        items.append({"code": "BLOOD", "priority": "high", "task": f"Alert blood bank for urgent cross-match / MTP. {bg_note}"})
    if "SPN" in norm or mechanism == "2W":
        items.append({"code": "SPINE", "priority": "high" if "SPN" in norm else "medium", "task": "Prepare cervical collar, rigid spinal board & inline immobilization team."})
    if "TRP" in norm:
        items.append({"code": "CRUSH", "priority": "high", "task": "Anticipate crush / prolonged extrication trauma & IV fluid resuscitation."})
    if "CHD" in norm:
        items.append({"code": "PEDS", "priority": "high", "task": "Alert pediatric emergency team & weight-based dosing chart."})
    if "BRN" in norm:
        items.append({"code": "BURN", "priority": "medium", "task": "Stage sterile burn sheets, warmed Ringer's lactate & pain control."})
    if "FRC" in norm:
        items.append({"code": "ORTHO", "priority": "medium", "task": "Alert orthopedics & portable X-ray / splinting station."})
    if victim_count >= 2:
        items.append({"code": "SURGE", "priority": "high", "task": f"Multi-casualty alert ({victim_count} victims): free additional bays & staff."})
    if not items:
        items.append({"code": "STD", "priority": "low", "task": "Standard ED triage intake & vitals monitoring on arrival."})
    return items


def build_edar_export(
    incident: Incident,
    *,
    receiving_facility: Optional[Facility] = None,
    nearest_facility: Optional[Facility] = None,
) -> dict:
    """Export incident record shaped conceptually around MoRTH iRAD/eDAR fields."""
    flags = []
    try:
        flags = json.loads(incident.flags_json or "[]")
    except ValueError:
        flags = []

    def _diff_min(start, end) -> Optional[float]:
        if start is None or end is None:
            return None
        s = start.replace(tzinfo=None)
        e = end.replace(tzinfo=None)
        return round(max(0.0, (e - s).total_seconds() / 60.0), 2)

    severity_map = {"CR": "CRITICAL", "MD": "MODERATE", "MN": "MINOR"}
    skipped_note = None
    if incident.secondary_transfer_avoided and nearest_facility is not None:
        missing = []
        if not nearest_facility.has_24x7_er:
            missing.append("24x7 ER")
        if not nearest_facility.has_ct_scan and ("UNC" in flags or "NBR" in flags):
            missing.append("CT scan")
        if not nearest_facility.has_blood_bank and "BLD" in flags:
            missing.append("blood bank")
        if nearest_facility.trauma_tier in ("phc", "chc", "none"):
            missing.append(f"trauma tier ({nearest_facility.trauma_tier})")
        reason_str = ", ".join(missing) if missing else "lower trauma capability"
        skipped_note = f"{nearest_facility.name} (missing {reason_str})"

    return {
        "schema_version": "roadsos-edar-draft-v1",
        "disclaimer": (
            "Aligned conceptually to MoRTH iRAD/eDAR fields for pre-hospital handoff "
            "compatibility. This is NOT an official NIC/MoRTH production submission."
        ),
        "incident": {
            "public_code": incident.public_code,
            "source_channel": incident.source_channel,
            "status": incident.status,
            "reported_at_utc": iso_utc(incident.created_at),
            "coordinates": {"lat": round(incident.lat, 6), "lng": round(incident.lng, 6)},
            "weather_light_context": incident.weather_context,
            "vehicle_mechanism": incident.mechanism,
            "victim_count": incident.victim_count,
            "severity": severity_map.get(incident.severity, incident.severity),
            "injury_flags": flags,
            "landmark_note": incident.landmark_note,
            "raw_sms_packet": incident.sms_packet,
        },
        "medical_handoff": {
            "blood_group": incident.blood_group,
            "allergies": incident.allergies,
            "chronic_conditions": incident.chronic_conditions,
            "receiving_facility": receiving_facility.name if receiving_facility else None,
            "receiving_trauma_tier": receiving_facility.trauma_tier if receiving_facility else None,
            "secondary_transfer_avoided": bool(incident.secondary_transfer_avoided),
            "nearest_skipped_facility": skipped_note,
            "golden_hour_timeline_utc": {
                "reported_at": iso_utc(incident.created_at),
                "accepted_at": iso_utc(incident.accepted_at),
                "bay_ready_at": iso_utc(incident.bay_ready_at),
                "arrived_at": iso_utc(incident.arrived_at),
                "resolved_at": iso_utc(incident.resolved_at),
            },
            "response_metrics_min": {
                "report_to_accept_min": _diff_min(incident.created_at, incident.accepted_at),
                "report_to_bay_ready_min": _diff_min(incident.created_at, incident.bay_ready_at),
                "report_to_arrival_min": _diff_min(incident.created_at, incident.arrived_at),
            },
        },
    }
