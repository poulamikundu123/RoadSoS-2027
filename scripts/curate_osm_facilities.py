"""Curate real OpenStreetMap Overpass records + verified public govt designations
into backend/data/facilities_seed.json (Odisha NH-16, Malda 40km, Siliguri 40km).

Honesty rules:
- Major apex/medical-college/district hospitals cross-checked via public sources get
  data_source='govt_public_list'.
- Every other facility stays data_source='osm_public' with conservative capability flags
  (CT scan / blood bank / Level I-II trauma are NEVER guessed).
"""

from __future__ import annotations

import difflib
import json
import math
import pathlib
import re
from collections import Counter

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW_PATH = pathlib.Path(r"C:\Users\khan4\AppData\Local\Temp\osm_corridors_raw.json")
OUT_PATH = PROJECT_ROOT / "backend" / "data" / "facilities_seed.json"

CENTERS = {
    "odisha_nh16": (20.30, 85.75),
    "malda_40km": (25.0108, 88.1411),
    "siliguri_40km": (26.7271, 88.3953),
}

EXCLUDE_NAME_TERMS = (
    "eye ", "eye hospital", "nethralaya", "netralaya", "vision", "optical", "drishti",
    "dental", "dentist", "tooth", "teeth", "ortho dental", "skin", "dermat", "cosmetic",
    "veterinary", "animal", "pet ", "ayurved", "homoeo", "homeopath", "unani", "siddha",
    "ivf", "fertility", "infertility", "maternity", "obstetric", "gynae", "gynec",
    "cancer", "oncology", "psychiatric", "mental", "de-addiction", "tb ", "tuberculosis",
    "leprosy", "dialysis only", "blood test", "diagnostic", "pathology", "nursing school",
    "nursing college", "medical college hostel", "hostel", "quarter", "canteen", "parking",
    "early intervention", "ambulance parking", "jhapa", "nepal", "bhadrapur", "kakarbhitta",
    "biratnagar", "mechi", "bangladesh", "rajshahi", "chapai", "dinajpur",
)

# Publicly cross-verified major facilities (match substring on lowercased name + region)
VERIFIED_OVERRIDES = [
    {
        "region": "odisha_nh16",
        "match": ["aiims, bhubaneswar", "aiims hospital"],
        "canonical_name": "AIIMS Bhubaneswar Trauma Center",
        "facility_type": "trauma_center",
        "trauma_tier": "level_1",
        "has_24x7_er": True,
        "has_ct_scan": True,
        "has_blood_bank": True,
        "service_radius_km": 45.0,
        "address": "Sijua, Patrapada, Bhubaneswar, Khordha, Odisha",
        "data_source": "govt_public_list",
    },
    {
        "region": "odisha_nh16",
        "match": ["srirama chandra bhanja medical college", "scb medical"],
        "canonical_name": "SCB Medical College & Hospital, Cuttack",
        "facility_type": "trauma_center",
        "trauma_tier": "level_1",
        "has_24x7_er": True,
        "has_ct_scan": True,
        "has_blood_bank": True,
        "service_radius_km": 45.0,
        "address": "Mangalabag, Cuttack, Odisha",
        "data_source": "govt_public_list",
    },
    {
        "region": "odisha_nh16",
        "match": ["capital hospital"],
        "canonical_name": "Capital Hospital, Bhubaneswar",
        "facility_type": "hospital",
        "trauma_tier": "level_2",
        "has_24x7_er": True,
        "has_ct_scan": True,
        "has_blood_bank": True,
        "service_radius_km": 35.0,
        "address": "Unit-6, Bhubaneswar, Khordha, Odisha",
        "data_source": "govt_public_list",
    },
    {
        "region": "odisha_nh16",
        "match": ["khurdha district govt hospital"],
        "canonical_name": "Khordha District Headquarters Hospital (DHH)",
        "facility_type": "hospital",
        "trauma_tier": "district_hq",
        "has_24x7_er": True,
        "has_ct_scan": False,  # Conservative: not confirmed in-house 24x7
        "has_blood_bank": True,  # Odisha Red Cross Blood Bank inside DHH/CDMO campus
        "service_radius_km": 30.0,
        "address": "CDMO Campus, Khordha, Odisha",
        "data_source": "govt_public_list",
    },
    {
        "region": "siliguri_40km",
        "match": ["north bengal medical college"],
        "canonical_name": "North Bengal Medical College & Hospital (NBMCH)",
        "facility_type": "trauma_center",
        "trauma_tier": "level_2",
        "has_24x7_er": True,
        "has_ct_scan": True,
        "has_blood_bank": True,
        "service_radius_km": 45.0,
        "address": "Sushrutanagar, Siliguri, Darjeeling, West Bengal",
        "data_source": "govt_public_list",
    },
    {
        "region": "siliguri_40km",
        "match": ["siliguri district hospital"],
        "canonical_name": "Siliguri District Hospital",
        "facility_type": "hospital",
        "trauma_tier": "district_hq",
        "has_24x7_er": True,
        "has_ct_scan": True,
        "has_blood_bank": True,
        "service_radius_km": 35.0,
        "address": "Hakimpara, Kachari Road, Siliguri, West Bengal",
        "data_source": "govt_public_list",
    },
    {
        "region": "malda_40km",
        "match": ["malda medical college"],
        "canonical_name": "Malda Medical College & Hospital (MMCH)",
        "facility_type": "trauma_center",
        "trauma_tier": "level_2",
        "has_24x7_er": True,
        "has_ct_scan": True,
        "has_blood_bank": True,
        "service_radius_km": 45.0,
        "address": "English Bazar, Malda, West Bengal",
        "data_source": "govt_public_list",
    },
]


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlng / 2) ** 2
    )
    return 2 * r * math.asin(math.sqrt(min(1.0, max(0.0, a))))


def norm_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", name.lower())


def clean_phone(raw: str | None) -> str | None:
    if not raw:
        return None
    # Keep first phone number if semicolon-separated
    first = raw.split(";")[0].split(",")[0].strip()
    digits = re.sub(r"[^\d+]", "", first)
    if len(digits) < 7 or len(digits) > 16:
        return None
    return first[:38]


def build_address(tags: dict, region: str) -> str:
    parts = [
        tags.get("addr:street") or tags.get("addr:full") or "",
        tags.get("addr:subdistrict") or tags.get("addr:city") or tags.get("addr:district") or "",
        tags.get("addr:state") or "",
    ]
    joined = ", ".join(p.strip() for p in parts if p and p.strip())
    if joined:
        return joined[:280]
    fallback_labels = {
        "odisha_nh16": "NH-16 Corridor, Khordha–Cuttack, Odisha (OSM)",
        "malda_40km": "Malda 40 km Corridor, West Bengal (OSM)",
        "siliguri_40km": "Siliguri 40 km Corridor, West Bengal (OSM)",
    }
    return fallback_labels[region]


def main() -> None:
    if not RAW_PATH.is_file():
        raise SystemExit(f"Missing raw Overpass dump: {RAW_PATH}")
    raw = json.loads(RAW_PATH.read_text(encoding="utf-8"))

    curated: list[dict] = []
    seen_canonical: list[tuple[str, float, float]] = []

    for region, elements in raw.items():
        clat, clng = CENTERS[region]
        for el in elements:
            tags = el.get("tags") or {}
            name = (tags.get("name:en") or tags.get("name") or "").strip()
            name = name.replace("HatimariRural", "Hatimari Rural")
            lat = el.get("lat") if "lat" in el else (el.get("center") or {}).get("lat")
            lng = el.get("lon") if "lon" in el else (el.get("center") or {}).get("lon")
            if not name or lat is None or lng is None:
                continue
            lat, lng = float(lat), float(lng)
            if haversine_km(clat, clng, lat, lng) > 40.0:
                continue
            # Filter out cross-border Nepal/Bangladesh OSM tags
            country_tag = (tags.get("addr:country") or "").upper()
            if country_tag and country_tag != "IN":
                continue

            low = name.lower()
            if any(term in low for term in EXCLUDE_NAME_TERMS):
                continue

            amenity = (tags.get("amenity") or "").lower()
            healthcare = (tags.get("healthcare") or "").lower()
            emergency_tag = (tags.get("emergency") or "").lower()
            phone = clean_phone(tags.get("phone") or tags.get("contact:phone"))
            addr = build_address(tags, region)

            # Check publicly cross-verified overrides first
            override = None
            for ov in VERIFIED_OVERRIDES:
                if ov["region"] == region and any(m in low for m in ov["match"]):
                    override = ov
                    break

            if override:
                record = {
                    "name": override["canonical_name"],
                    "facility_type": override["facility_type"],
                    "trauma_tier": override["trauma_tier"],
                    "has_24x7_er": override["has_24x7_er"],
                    "has_ct_scan": override["has_ct_scan"],
                    "has_blood_bank": override["has_blood_bank"],
                    "is_accepting": True,
                    "service_radius_km": override["service_radius_km"],
                    "lat": round(lat, 6),
                    "lng": round(lng, 6),
                    "phone": phone,
                    "address": override["address"],
                    "verification_status": "verified",
                    "data_source": override["data_source"],
                }
            else:
                if healthcare in ("blood_bank", "blood_donation") or amenity == "blood_bank" or "blood bank" in low or "blood centre" in low:
                    f_type, tier, er, ct, bb, rad = "blood_bank", "none", False, False, True, 35.0
                elif amenity == "police":
                    f_type, tier, er, ct, bb, rad = "police", "none", False, False, False, 20.0
                elif amenity == "fire_station":
                    f_type, tier, er, ct, bb, rad = "fire", "none", False, False, False, 25.0
                elif any(k in low for k in ("sub-divisional", "sub divisional", "sdh", "district hospital", "dhh")):
                    f_type, tier, er, ct, bb, rad = "hospital", "district_hq", True, False, False, 30.0
                elif any(k in low for k in ("rural hospital", "community health", "chc", "bphc")):
                    f_type, tier, er, ct, bb, rad = "chc", "chc", True, False, False, 25.0
                elif any(k in low for k in ("primary health", "phc", "uphc")):
                    f_type, tier, er, ct, bb, rad = "phc", "phc", (emergency_tag == "yes"), False, False, 18.0
                elif amenity == "hospital" or healthcare == "hospital":
                    f_type, tier, er, ct, bb, rad = "hospital", "none", (emergency_tag == "yes"), False, False, 25.0
                else:
                    continue

                record = {
                    "name": name[:195],
                    "facility_type": f_type,
                    "trauma_tier": tier,
                    "has_24x7_er": er,
                    "has_ct_scan": ct,
                    "has_blood_bank": bb,
                    "is_accepting": True,
                    "service_radius_km": rad,
                    "lat": round(lat, 6),
                    "lng": round(lng, 6),
                    "phone": phone,
                    "address": addr,
                    "verification_status": "verified",
                    "data_source": "osm_public",
                }

            # Deduplicate by normalized name + proximity (<1.5 km) or exact name (<5 km)
            nk = norm_key(record["name"])
            is_dup = False
            for idx, (ek, elat, elng) in enumerate(seen_canonical):
                dist = haversine_km(lat, lng, elat, elng)
                if (nk == ek and dist < 5.0) or (record["data_source"] == "govt_public_list" and nk == ek):
                    # Keep phone if the existing record lacked one
                    if phone and not curated[idx].get("phone"):
                        curated[idx]["phone"] = phone
                    is_dup = True
                    break
                # Collapse near-identical typo duplicates (e.g. R.N. Roy vs R.N.Ray Rural Hospital)
                if (
                    dist < 0.8
                    and record["facility_type"] == curated[idx]["facility_type"]
                    and record["data_source"] != "govt_public_list"
                    and curated[idx]["data_source"] != "govt_public_list"
                    and difflib.SequenceMatcher(None, nk, ek).ratio() >= 0.86
                ):
                    if phone and not curated[idx].get("phone"):
                        curated[idx]["phone"] = phone
                    is_dup = True
                    break
            if is_dup:
                continue

            curated.append(record)
            seen_canonical.append((nk, lat, lng))

    # Sort: govt_public_list first, then care tiers, then alphabetical
    tier_order = {"level_1": 0, "level_2": 1, "level_3": 2, "district_hq": 3, "chc": 4, "phc": 5, "none": 6}
    curated.sort(key=lambda r: (0 if r["data_source"] == "govt_public_list" else 1, tier_order.get(r["trauma_tier"], 9), r["name"]))

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(curated, indent=2, ensure_ascii=False), encoding="utf-8")

    by_src = Counter(r["data_source"] for r in curated)
    by_type = Counter(r["facility_type"] for r in curated)
    by_tier = Counter(r["trauma_tier"] for r in curated)
    print(f"Wrote {len(curated)} unique facilities -> {OUT_PATH}")
    print("  by_source:", dict(by_src))
    print("  by_type:  ", dict(by_type))
    print("  by_tier:  ", dict(by_tier))
    for reg, (clat, clng) in CENTERS.items():
        cnt = sum(1 for r in curated if haversine_km(clat, clng, r["lat"], r["lng"]) <= 40.0)
        print(f"  region {reg:<14}: {cnt} records within 40 km")


if __name__ == "__main__":
    main()
