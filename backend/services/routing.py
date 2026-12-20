"""Capability-matched offline routing (zero API keys, no fake live ICU feeds).

Uses 4 verifiable static flags (trauma_tier, has_24x7_er, has_ct_scan, has_blood_bank)
plus the facility-managed live toggle (is_accepting).

Speed/ETA note (Rule 02 honesty):
- When ENABLE_OSRM=1 and offline=False, attempts public OSRM polyline lookup and caches it.
- Otherwise falls back cleanly to Haversine * 1.3 road-tortuosity factor with explicit
  heuristic weather/light multipliers (NOT live traffic/weather).
"""

from __future__ import annotations

import json
import logging
import math
from typing import Optional

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import settings
from backend.models import Facility, RouteCache

logger = logging.getLogger(__name__)

EARTH_RADIUS_KM = 6371.0
ROAD_TORTUOSITY_FACTOR = 1.30
BASE_SPEED_KMH = 45.0  # Blended rural/highway ambulance estimate (heuristic)

# Explicitly heuristic multipliers (disclosed in API response & README)
WEATHER_SPEED_MULTIPLIERS = {
    "clear_day": 1.00,
    "night": 0.80,
    "rain": 0.70,
    "night_rain": 0.60,
}

TRAUMA_TIER_RANK = {
    "level_1": 6,
    "level_2": 5,
    "level_3": 4,
    "district_hq": 3,
    "chc": 2,
    "phc": 1,
    "none": 0,
}

DEFINITIVE_TRAUMA_TIERS = {"level_1", "level_2", "level_3", "district_hq"}
CARE_FACILITY_TYPES = {"trauma_center", "hospital", "chc", "phc"}


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = (
        math.sin(d_lat / 2.0) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lng / 2.0) ** 2
    )
    return EARTH_RADIUS_KM * 2.0 * math.asin(math.sqrt(min(1.0, max(0.0, a))))


def estimate_road_and_eta(
    lat1: float,
    lng1: float,
    lat2: float,
    lng2: float,
    *,
    weather_context: str = "clear_day",
    offline: bool = False,
    db: Optional[Session] = None,
) -> dict:
    """Return distance_km, eta_min, geometry [[lat,lng],...], eta_source."""
    mult = WEATHER_SPEED_MULTIPLIERS.get(weather_context, 1.0)
    effective_speed_kmh = max(10.0, BASE_SPEED_KMH * mult)

    start_key = f"{round(lat1, 3):.3f},{round(lng1, 3):.3f}"
    end_key = f"{round(lat2, 4):.4f},{round(lng2, 4):.4f}"

    if db is not None and not offline:
        cached = db.scalar(
            select(RouteCache).where(
                RouteCache.start_key == start_key,
                RouteCache.end_key == end_key,
            )
        )
        if cached is not None:
            try:
                geom = json.loads(cached.geometry_json)
            except ValueError:
                geom = [[lat1, lng1], [lat2, lng2]]
            return {
                "distance_km": round(cached.distance_km, 2),
                "eta_min": round(cached.eta_min / mult, 1),
                "geometry": geom,
                "eta_source": f"{cached.source}_cached_heuristic_weather",
            }

    if settings.enable_osrm and not offline:
        url = f"{settings.osrm_base_url}/route/v1/driving/{lng1},{lat1};{lng2},{lat2}"
        try:
            resp = httpx.get(
                url,
                params={"overview": "full", "geometries": "geojson"},
                timeout=settings.osrm_timeout_seconds,
            )
            if resp.status_code == 200:
                payload = resp.json()
                routes = payload.get("routes") or []
                if routes:
                    route = routes[0]
                    dist_km = float(route.get("distance", 0.0)) / 1000.0
                    base_eta_min = float(route.get("duration", 0.0)) / 60.0
                    coords_lonlat = route.get("geometry", {}).get("coordinates") or []
                    geom = [[c[1], c[0]] for c in coords_lonlat] if coords_lonlat else [[lat1, lng1], [lat2, lng2]]
                    if db is not None and dist_km > 0:
                        db.add(
                            RouteCache(
                                start_key=start_key,
                                end_key=end_key,
                                geometry_json=json.dumps(geom),
                                distance_km=dist_km,
                                eta_min=base_eta_min,
                                source="osrm",
                            )
                        )
                        try:
                            db.commit()
                        except Exception:
                            db.rollback()
                    return {
                        "distance_km": round(dist_km, 2),
                        "eta_min": round(base_eta_min / mult, 1),
                        "geometry": geom,
                        "eta_source": "osrm_heuristic_weather",
                    }
        except Exception as exc:
            logger.debug("OSRM lookup unavailable, falling back to Haversine: %s", exc)

    straight_km = haversine_km(lat1, lng1, lat2, lng2)
    road_km = straight_km * ROAD_TORTUOSITY_FACTOR
    eta_min = (road_km / effective_speed_kmh) * 60.0
    return {
        "distance_km": round(road_km, 2),
        "eta_min": round(eta_min, 1),
        "geometry": [[round(lat1, 6), round(lng1, 6)], [round(lat2, 6), round(lng2, 6)]],
        "eta_source": "haversine_heuristic",
    }


def required_capabilities(severity: str, flags: list[str]) -> dict:
    norm = {str(f).strip().upper() for f in flags}
    need_er = True
    need_definitive_tier = severity == "CR"
    need_ct = bool(norm & {"UNC", "NBR", "SPN"})
    need_blood = "BLD" in norm
    return {
        "require_24x7_er": need_er,
        "require_definitive_tier": need_definitive_tier,
        "prefer_ct_scan": need_ct,
        "prefer_blood_bank": need_blood,
    }


def _facility_missing_list(fac: Facility, req: dict) -> list[str]:
    missing: list[str] = []
    if req["require_24x7_er"] and not fac.has_24x7_er:
        missing.append("24x7 ER")
    if req["require_definitive_tier"] and fac.trauma_tier not in DEFINITIVE_TRAUMA_TIERS:
        missing.append(f"trauma tier ({fac.trauma_tier})")
    if req["prefer_ct_scan"] and not fac.has_ct_scan:
        missing.append("CT scan")
    if req["prefer_blood_bank"] and not fac.has_blood_bank:
        missing.append("blood bank")
    return missing


def _serialize_candidate(fac: Facility, route_info: dict, req: dict) -> dict:
    missing = _facility_missing_list(fac, req)
    return {
        "id": fac.id,
        "name": fac.name,
        "facility_type": fac.facility_type,
        "trauma_tier": fac.trauma_tier,
        "has_24x7_er": fac.has_24x7_er,
        "has_ct_scan": fac.has_ct_scan,
        "has_blood_bank": fac.has_blood_bank,
        "is_accepting": fac.is_accepting,
        "phone": fac.phone,
        "address": fac.address,
        "lat": fac.lat,
        "lng": fac.lng,
        "data_source": fac.data_source,
        "distance_km": route_info["distance_km"],
        "eta_min": route_info["eta_min"],
        "eta_source": route_info["eta_source"],
        "geometry": route_info["geometry"],
        "missing_capabilities": missing,
        "meets_full_match": len(missing) == 0,
    }


def recommend_facilities(
    db: Session,
    *,
    lat: float,
    lng: float,
    severity: str = "CR",
    flags: Optional[list[str]] = None,
    weather_context: str = "clear_day",
    offline: bool = False,
) -> dict:
    """Compare Naïve Nearest-Pin vs Capability-Matched Accepting Facility."""
    flag_list = [str(f).strip().upper() for f in (flags or [])]
    req = required_capabilities(severity, flag_list)

    all_verified = db.scalars(
        select(Facility).where(
            Facility.verification_status.in_(("verified", "reverify")),
            Facility.facility_type.in_(CARE_FACILITY_TYPES),
        )
    ).all()

    if not all_verified:
        return {
            "severity": severity,
            "weather_context": weather_context,
            "weather_speed_multiplier": WEATHER_SPEED_MULTIPLIERS.get(weather_context, 1.0),
            "eta_disclaimer": "ETA uses heuristic road-factor and weather/light multipliers — not live traffic.",
            "requirements": req,
            "nearest": None,
            "recommended": None,
            "secondary_transfer_avoided": False,
            "extra_eta_min": 0.0,
            "explanation": "No verified care facilities are currently available in the database.",
            "diverting_skipped_count": 0,
            "candidates": [],
        }

    # Straight-line sort first; compute full route info for nearest 10
    ranked_all = sorted(
        all_verified,
        key=lambda f: haversine_km(lat, lng, f.lat, f.lng),
    )

    nearest_raw = ranked_all[0]
    nearest_route = estimate_road_and_eta(
        lat, lng, nearest_raw.lat, nearest_raw.lng,
        weather_context=weather_context, offline=offline, db=db,
    )
    nearest_out = _serialize_candidate(nearest_raw, nearest_route, req)

    accepting = [f for f in ranked_all if f.is_accepting]
    diverting_skipped = len(ranked_all) - len(accepting)

    if not accepting:
        return {
            "severity": severity,
            "weather_context": weather_context,
            "weather_speed_multiplier": WEATHER_SPEED_MULTIPLIERS.get(weather_context, 1.0),
            "eta_disclaimer": "ETA uses heuristic road-factor and weather/light multipliers — not live traffic.",
            "requirements": req,
            "nearest": nearest_out,
            "recommended": None,
            "secondary_transfer_avoided": False,
            "extra_eta_min": 0.0,
            "explanation": "All verified nearby facilities are currently marked Diverting. Call 108 / 112 immediately.",
            "diverting_skipped_count": diverting_skipped,
            "candidates": [nearest_out],
        }

    # Evaluate up to 10 closest accepting facilities for capability matching
    candidates_out: list[dict] = []
    for fac in accepting[:10]:
        r_info = estimate_road_and_eta(
            lat, lng, fac.lat, fac.lng,
            weather_context=weather_context, offline=offline, db=db,
        )
        candidates_out.append(_serialize_candidate(fac, r_info, req))

    # Matching priority:
    # 1. Minor injuries -> nearest accepting facility with 24x7 ER (avoid crowding Level I)
    # 2. Critical/Moderate -> full capability match first, then minimum missing core caps, then ETA
    def _sort_key(item: dict) -> tuple:
        if severity == "MN":
            er_penalty = 0 if item["has_24x7_er"] else 1
            return (er_penalty, item["eta_min"], TRAUMA_TIER_RANK.get(item["trauma_tier"], 0))
        missing = item["missing_capabilities"]
        core_penalty = 0
        if req["require_24x7_er"] and "24x7 ER" in missing:
            core_penalty += 4
        if req["require_definitive_tier"] and any(m.startswith("trauma tier") for m in missing):
            core_penalty += 4
        if req["prefer_ct_scan"] and "CT scan" in missing:
            core_penalty += 2
        if req["prefer_blood_bank"] and "blood bank" in missing:
            core_penalty += 2
        return (core_penalty, item["eta_min"], -TRAUMA_TIER_RANK.get(item["trauma_tier"], 0))

    candidates_out.sort(key=_sort_key)
    recommended = candidates_out[0]

    # Secondary transfer avoided if nearest facility lacked required capability (or was diverting)
    # and recommended facility fulfills strictly fewer missing requirements!
    nearest_missing = nearest_out["missing_capabilities"]
    rec_missing = recommended["missing_capabilities"]
    secondary_avoided = (
        recommended["id"] != nearest_out["id"]
        and severity in ("CR", "MD")
        and (
            (len(rec_missing) < len(nearest_missing))
            or (not nearest_out["is_accepting"])
        )
    )
    extra_eta = round(max(0.0, recommended["eta_min"] - nearest_out["eta_min"]), 1)

    if recommended["id"] == nearest_out["id"]:
        if rec_missing:
            explanation = (
                f"Nearest accepting facility ({recommended['name']}) selected as best available option; "
                f"note missing: {', '.join(rec_missing)}."
            )
        else:
            explanation = f"Nearest facility ({recommended['name']}) already meets all required capabilities."
    elif secondary_avoided:
        if not nearest_out["is_accepting"]:
            explanation = (
                f"Skipped nearest facility {nearest_out['name']} (currently Diverting). "
                f"Recommended {recommended['name']} (+{extra_eta} min)."
            )
        else:
            explanation = (
                f"Skipped {nearest_out['name']} (missing: {', '.join(nearest_missing)} -> secondary-transfer risk). "
                f"Recommended {recommended['name']} (+{extra_eta} min, definitive care)."
            )
    else:
        explanation = f"Recommended {recommended['name']} ({recommended['eta_min']} min)."

    return {
        "severity": severity,
        "weather_context": weather_context,
        "weather_speed_multiplier": WEATHER_SPEED_MULTIPLIERS.get(weather_context, 1.0),
        "eta_disclaimer": "ETA uses heuristic road-factor and weather/light multipliers — not live traffic.",
        "requirements": req,
        "nearest": nearest_out,
        "recommended": recommended,
        "secondary_transfer_avoided": secondary_avoided,
        "extra_eta_min": extra_eta,
        "explanation": explanation,
        "diverting_skipped_count": diverting_skipped,
        "candidates": candidates_out[:6],
    }
