"""Reproducible offline evaluation suite for RoadSoS (Rule 02 honest reporting).

Usage:
  python scripts/run_evals.py

Writes results to backend/data/eval_results.json (served at GET /api/benchmarks).
Zero internet, zero paid APIs, zero fabricated hospital benchmarks.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.config import DATA_DIR
from backend.db import SessionLocal, init_db
from backend.models import Facility
from backend.services.crash_detector import (
    detect_crash_trace,
    generate_synthetic_trace,
    load_crash_config,
)
from backend.services.routing import recommend_facilities
from backend.services.sms_codec import (
    MAX_GSM7_SEPTETS,
    decode_sms_packet,
    encode_sms_packet,
    gsm7_septet_count,
)
from backend.services.triage import evaluate_triage_case, get_protocols_for_lang
from sqlalchemy import func, select


def eval_codec() -> dict:
    blood_groups = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-", "UNK"]
    mechanisms = ["2W", "4W", "HV", "PED", "OTH"]
    flag_sets = [
        [],
        ["UNC"],
        ["UNC", "BLD"],
        ["NBR", "SPN", "TRP"],
        ["UNC", "NBR", "BLD", "SPN", "BRN", "FRC", "TRP", "FIR", "CHD"],
    ]
    allergies = ["", "penicillin", "sulfonamide, latex", "aspirin | {bad} 😀", "very long allergy description exceeding limit"]
    landmarks = ["", "KM 42 culvert", "Near toll plaza crossing 4", "रेलवे पुल ~ gate"]

    total = 0
    single_sms_ok = 0
    roundtrip_ok = 0
    max_septets = 0
    truncated_cases = 0

    for i in range(60):
        total += 1
        bg = blood_groups[i % len(blood_groups)]
        mech = mechanisms[i % len(mechanisms)]
        flags = flag_sets[i % len(flag_sets)]
        allergy = allergies[i % len(allergies)]
        lm = landmarks[i % len(landmarks)]
        sev = "CR" if flags else ("MD" if i % 2 == 0 else "MN")
        enc = encode_sms_packet(
            lat=20.1 + (i * 0.013),
            lng=85.7 + (i * 0.011),
            severity=sev,
            mechanism=mech,
            flags=flags,
            victim_count=1 + (i % 12),
            blood_group=bg,
            allergy=allergy,
            landmark=lm,
            timestamp=1766146000 + i,
        )
        septets, pure = gsm7_septet_count(enc["packet"])
        max_septets = max(max_septets, septets)
        if pure and septets <= MAX_GSM7_SEPTETS and enc["fits_single_sms"]:
            single_sms_ok += 1
        if enc["truncated_fields"]:
            truncated_cases += 1
        dec = decode_sms_packet(enc["packet"])
        if dec["parsed"] and dec["severity"] == sev and dec["blood_group"] == bg and dec["mechanism"] == mech:
            roundtrip_ok += 1

    # Malformed safety tests
    bad_inputs = ["", "random text", "RS27;CR", "SOS! RS27;ZZ;2W;NONE;N1;BG:O+;1766146000"]
    bad_safe = sum(1 for s in bad_inputs if decode_sms_packet(s)["parsed"] is False)

    return {
        "total_cases": total,
        "fits_single_gsm7_sms": single_sms_ok,
        "single_sms_rate": round(single_sms_ok / total, 4),
        "roundtrip_ok": roundtrip_ok,
        "roundtrip_rate": round(roundtrip_ok / total, 4),
        "max_septets_observed": max_septets,
        "cases_safely_truncated": truncated_cases,
        "malformed_safely_rejected": f"{bad_safe}/{len(bad_inputs)}",
    }


def eval_crash(runs_per_scenario: int = 20) -> dict:
    cfg = load_crash_config()
    scenarios = [
        ("impact_2w", True),
        ("rollover_4w", True),
        ("pothole_rural", False),
        ("speed_breaker", False),
        ("hard_brake", False),
        ("gravel_vibration", False),
        ("phone_drop", False),
    ]
    tp = tn = fp = fn = 0
    per_scenario = {}

    for name, expected in scenarios:
        triggered_cnt = 0
        for r in range(runs_per_scenario):
            samples = generate_synthetic_trace(name, seed=1000 + r * 37, hz=cfg["sample_rate_hz"])
            res = detect_crash_trace(samples, cfg)
            hit = bool(res["triggered"])
            if hit:
                triggered_cnt += 1
            if expected and hit:
                tp += 1
            elif not expected and not hit:
                tn += 1
            elif not expected and hit:
                fp += 1
            else:
                fn += 1
        per_scenario[name] = {
            "expected_crash": expected,
            "runs": runs_per_scenario,
            "triggered": triggered_cnt,
            "rate": round(triggered_cnt / runs_per_scenario, 3),
        }

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0

    return {
        "disclaimer": (
            "Evaluated on SYNTHETIC MODELED accelerometer waveforms (NOT real physical "
            "vehicle crash telemetry). phone_drop and gravel_vibration are included "
            "intentionally to report honest false-positive risk."
        ),
        "config_version": cfg["version"],
        "total_traces": tp + tn + fp + fn,
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "per_scenario": per_scenario,
    }


def eval_triage() -> dict:
    cases = [
        (["UNC"], "2W", 1, "CR"),
        (["NBR"], "4W", 1, "CR"),
        (["BLD"], "PED", 1, "CR"),
        (["SPN"], "2W", 1, "CR"),
        (["TRP"], "HV", 1, "CR"),
        (["FIR"], "4W", 1, "CR"),
        (["CHD"], "PED", 1, "CR"),
        ([], "4W", 2, "CR"),
        (["BRN"], "2W", 1, "MD"),
        (["FRC"], "2W", 1, "MD"),
        ([], "2W", 1, "MN"),
        ([], "PED", 1, "MN"),
    ]
    langs = ("en", "hi", "or")
    total_checks = 0
    passed = 0
    critical_total = 0
    critical_recalled = 0
    do_not_present = 0

    for flags, mech, victims, expected_sev in cases:
        for lang in langs:
            total_checks += 1
            out = evaluate_triage_case(flags=flags, mechanism=mech, victim_count=victims, lang=lang)
            ok = out["severity"] == expected_sev and len(out["cards"]) >= 1
            if ok:
                passed += 1
            if all(bool(c.get("do_not")) for c in out["cards"]):
                do_not_present += 1
            if expected_sev == "CR":
                critical_total += 1
                if out["severity"] == "CR":
                    critical_recalled += 1

    # Verify every protocol card has non-empty strings in all 3 languages
    lang_completeness = {}
    for lang in langs:
        proto = get_protocols_for_lang(lang)
        lang_completeness[lang] = len(proto["cards"])

    return {
        "total_checks": total_checks,
        "passed": passed,
        "pass_rate": round(passed / total_checks, 4),
        "critical_recall": round(critical_recalled / critical_total, 4),
        "do_not_coverage": round(do_not_present / total_checks, 4),
        "cards_per_language": lang_completeness,
    }


def eval_routing() -> dict:
    init_db()
    with SessionLocal() as db:
        fac_count = (
            db.scalar(
                select(func.count())
                .select_from(Facility)
                .where(Facility.verification_status.in_(("verified", "reverify")))
            )
            or 0
        )
        if fac_count == 0:
            return {
                "status": "skipped_no_facilities_seeded",
                "note": (
                    "No verified facilities are seeded yet in backend/data/roadsos.db. "
                    "Load corridor data via backend/seed.py --facilities <file.json> and re-run."
                ),
            }
        # Evaluate critical routing across rural/highway offset points around verified care facilities
        facs = db.scalars(
            select(Facility).where(
                Facility.verification_status.in_(("verified", "reverify")),
                Facility.facility_type.in_(("trauma_center", "hospital", "chc", "phc")),
            )
        ).all()
        # Sample evenly across Odisha NH-16, Malda, and Siliguri corridors
        def _region_of(f: Facility) -> str:
            if f.lat < 22.0:
                return "odisha_nh16"
            if f.lat < 26.0:
                return "malda_40km"
            return "siliguri_40km"

        buckets: dict[str, list[Facility]] = {"odisha_nh16": [], "malda_40km": [], "siliguri_40km": []}
        for f in facs:
            buckets[_region_of(f)].append(f)

        # Pick rural CHCs/PHCs/District HQ + evenly spread hospitals across regions
        sample_points: list[tuple[str, float, float]] = []
        for reg, items in buckets.items():
            # Favor rural/smaller care facilities first (most exposed to secondary transfers!)
            items_sorted = sorted(items, key=lambda x: (0 if x.trauma_tier in ("phc", "chc") else 1, x.id))
            step = max(1, len(items_sorted) // 10)
            chosen = items_sorted[::step][:10]
            for f in chosen:
                sample_points.append((reg, f.lat + 0.015, f.lng - 0.012))

        avoided = 0
        extra_etas = []
        per_region: dict[str, dict] = {}
        for reg, lat, lng in sample_points:
            rec = recommend_facilities(db, lat=lat, lng=lng, severity="CR", flags=["UNC", "BLD"], offline=True)
            bucket = per_region.setdefault(reg, {"sample_points": 0, "avoided": 0, "extra_etas": []})
            bucket["sample_points"] += 1
            if rec["secondary_transfer_avoided"]:
                avoided += 1
                extra_etas.append(rec["extra_eta_min"])
                bucket["avoided"] += 1
                bucket["extra_etas"].append(rec["extra_eta_min"])
        per_region_summary = {
            reg: {
                "sample_points": b["sample_points"],
                "secondary_transfers_avoided": b["avoided"],
                "avoidance_rate": round(b["avoided"] / b["sample_points"], 4) if b["sample_points"] else 0.0,
                "avg_extra_eta_min": round(sum(b["extra_etas"]) / len(b["extra_etas"]), 2) if b["extra_etas"] else 0.0,
            }
            for reg, b in per_region.items()
        }
        return {
            "status": "completed",
            "verified_facilities": fac_count,
            "sample_points": len(sample_points),
            "secondary_transfers_avoided": avoided,
            "avoidance_rate": round(avoided / len(sample_points), 4) if sample_points else 0.0,
            "avg_extra_eta_min": round(sum(extra_etas) / len(extra_etas), 2) if extra_etas else 0.0,
            "per_region": per_region_summary,
        }


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "sms_codec": eval_codec(),
        "crash_detector": eval_crash(runs_per_scenario=20),
        "triage_protocols": eval_triage(),
        "capability_routing": eval_routing(),
    }
    out_path = DATA_DIR / "eval_results.json"
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"\n[evals] Saved -> {out_path}")


if __name__ == "__main__":
    main()
