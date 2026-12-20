"""Reference crash-detector algorithm & synthetic replay waveforms.

Uses shared thresholds from backend/data/crash_detector_config.json so the
frontend JS DeviceMotion detector and scripts/eval_crash.py stay identical.

IMPORTANT (Rule 02 honesty):
All replay/evaluation traces generated here are SYNTHETIC MODELED waveforms
based on impact physics envelopes — NOT physical crash-test telemetry.
"""

from __future__ import annotations

import json
import math
import random
from functools import lru_cache

from backend.config import DATA_DIR


@lru_cache(maxsize=1)
def load_crash_config() -> dict:
    path = DATA_DIR / "crash_detector_config.json"
    return json.loads(path.read_text(encoding="utf-8"))


def detect_crash_trace(samples: list[dict], config: dict | None = None) -> dict:
    """Evaluate a time series of {t, ax, ay, az} (units: g) for crash signature.

    Two-stage guard against rural potholes / speed-breakers:
      1. Peak impulse >= impact_peak_g AND either sustained >= sustained_g samples
         OR high jerk spike (>= jerk_threshold_g_per_s).
      2. Post-impact quiet/tilt check over post_impact_window_s:
         either device stops moving (std < post_impact_still_std_g) OR
         orientation changes significantly (tilt >= post_impact_min_tilt_deg).
    """
    cfg = config or load_crash_config()
    if len(samples) < 5:
        return {"triggered": False, "peak_g": 0.0, "max_jerk_g_s": 0.0, "reason": "insufficient_samples"}

    mags = [math.sqrt(s["ax"] ** 2 + s["ay"] ** 2 + s["az"] ** 2) for s in samples]
    peak_g = max(mags)
    peak_idx = mags.index(peak_g)

    max_jerk = 0.0
    for i in range(1, len(samples)):
        dt = max(1e-3, float(samples[i]["t"]) - float(samples[i - 1]["t"]))
        jerk = abs(mags[i] - mags[i - 1]) / dt
        if jerk > max_jerk:
            max_jerk = jerk

    sustained_count = sum(1 for m in mags if m >= cfg["sustained_g"])
    stage1_ok = peak_g >= cfg["impact_peak_g"] and (
        sustained_count >= cfg["min_sustained_samples"] or max_jerk >= cfg["jerk_threshold_g_per_s"]
    )
    if not stage1_ok:
        return {
            "triggered": False,
            "peak_g": round(peak_g, 2),
            "max_jerk_g_s": round(max_jerk, 1),
            "sustained_samples": sustained_count,
            "reason": "below_impact_threshold",
        }

    # Baseline gravity vector before impact (average of first ~1s)
    pre_slice = samples[: max(1, min(peak_idx, int(cfg["sample_rate_hz"])))]
    bx = sum(s["ax"] for s in pre_slice) / len(pre_slice)
    by = sum(s["ay"] for s in pre_slice) / len(pre_slice)
    bz = sum(s["az"] for s in pre_slice) / len(pre_slice)
    b_norm = math.sqrt(bx * bx + by * by + bz * bz) or 1.0

    # Post-impact window (skip 0.4s rebound)
    t_peak = float(samples[peak_idx]["t"])
    post = [
        (samples[i], mags[i])
        for i in range(peak_idx, len(samples))
        if t_peak + 0.4 <= float(samples[i]["t"]) <= t_peak + 0.4 + cfg["post_impact_window_s"]
    ]
    if len(post) < 5:
        return {
            "triggered": True,
            "peak_g": round(peak_g, 2),
            "max_jerk_g_s": round(max_jerk, 1),
            "sustained_samples": sustained_count,
            "post_std_g": None,
            "tilt_deg": None,
            "reason": "impact_detected_short_tail",
        }

    post_mags = [m for _, m in post]
    mean_m = sum(post_mags) / len(post_mags)
    post_std = math.sqrt(sum((m - mean_m) ** 2 for m in post_mags) / len(post_mags))

    px = sum(s["ax"] for s, _ in post) / len(post)
    py = sum(s["ay"] for s, _ in post) / len(post)
    pz = sum(s["az"] for s, _ in post) / len(post)
    p_norm = math.sqrt(px * px + py * py + pz * pz) or 1.0
    cos_ang = max(-1.0, min(1.0, (bx * px + by * py + bz * pz) / (b_norm * p_norm)))
    tilt_deg = math.degrees(math.acos(cos_ang))

    # A vehicle that bounces over a pothole keeps moving with ongoing road vibration
    still_ok = post_std <= cfg["post_impact_still_std_g"]
    tilt_ok = tilt_deg >= cfg["post_impact_min_tilt_deg"]
    triggered = still_ok or tilt_ok

    return {
        "triggered": triggered,
        "peak_g": round(peak_g, 2),
        "max_jerk_g_s": round(max_jerk, 1),
        "sustained_samples": sustained_count,
        "post_std_g": round(post_std, 3),
        "tilt_deg": round(tilt_deg, 1),
        "reason": "crash_signature_matched" if triggered else "filtered_continued_motion",
    }


def generate_synthetic_trace(scenario: str, seed: int = 42, hz: int = 50, duration_s: float = 5.0) -> list[dict]:
    """Generate a single deterministic synthetic accelerometer trace ({t, ax, ay, az})."""
    rng = random.Random(seed)
    n = int(hz * duration_s)
    samples: list[dict] = []
    t_hit = 1.6

    for i in range(n):
        t = i / hz
        # Default upright phone baseline (1g on +Z) + mild road vibration
        ax = rng.gauss(0.0, 0.06)
        ay = rng.gauss(0.0, 0.06)
        az = 1.0 + rng.gauss(0.0, 0.06)

        if scenario == "impact_2w":
            # High-speed frontal crash + bike falls sideways (~80 deg tilt) & comes to rest
            if t_hit <= t < t_hit + 0.14:
                env = math.sin(math.pi * (t - t_hit) / 0.14)
                ax += rng.uniform(5.2, 8.5) * env
                ay += rng.uniform(-2.0, 2.0) * env
            elif t >= t_hit + 0.14:
                # Fallen flat on side with very low post-crash motion
                ax = rng.gauss(0.95, 0.03)
                ay = rng.gauss(0.25, 0.03)
                az = rng.gauss(0.12, 0.03)

        elif scenario == "rollover_4w":
            # Multi-peak tumbling envelope + inverted resting orientation (~150 deg)
            if t_hit <= t < t_hit + 0.65:
                env = abs(math.sin(2.5 * math.pi * (t - t_hit) / 0.65))
                ax += 4.8 * env * math.cos(8 * (t - t_hit))
                ay += 4.6 * env * math.sin(8 * (t - t_hit))
                az = 1.0 + 3.2 * env
            elif t >= t_hit + 0.65:
                ax = rng.gauss(0.35, 0.04)
                ay = rng.gauss(0.20, 0.04)
                az = rng.gauss(-0.90, 0.04)

        elif scenario == "pothole_rural":
            # Sharp vertical spike, vehicle keeps moving over rough road (no tilt, high post std)
            if t_hit <= t < t_hit + 0.09:
                env = math.sin(math.pi * (t - t_hit) / 0.09)
                az += rng.uniform(3.2, 5.1) * env
            elif t >= t_hit + 0.09:
                ax = rng.gauss(0.0, 0.55)
                ay = rng.gauss(0.0, 0.52)
                az = 1.0 + rng.gauss(0.0, 0.60)

        elif scenario == "speed_breaker":
            # Two mild vertical bumps, upright, continued road noise
            if t_hit <= t < t_hit + 0.20:
                az += 1.9 * math.sin(math.pi * (t - t_hit) / 0.20)
            elif t_hit + 0.35 <= t < t_hit + 0.55:
                az += 1.6 * math.sin(math.pi * (t - (t_hit + 0.35)) / 0.20)
            elif t >= t_hit + 0.55:
                ax = rng.gauss(0.0, 0.35)
                ay = rng.gauss(0.0, 0.35)
                az = 1.0 + rng.gauss(0.0, 0.38)

        elif scenario == "hard_brake":
            # Sustained deceleration (~1.1g - 1.5g) well below crash peak
            if t_hit <= t < t_hit + 1.2:
                ax -= rng.uniform(0.9, 1.45)

        elif scenario == "gravel_vibration":
            # Heavy unpaved rural road vibration — occasional high peak noise
            ax = rng.gauss(0.0, 0.95)
            ay = rng.gauss(0.0, 0.95)
            az = 1.0 + rng.gauss(0.0, 1.15)
            if rng.random() < 0.03:
                az += rng.uniform(2.5, 4.0)

        elif scenario == "phone_drop":
            # Intentional honest failure case: short free-fall + hard concrete spike + flat rest!
            if t_hit - 0.35 <= t < t_hit:
                ax, ay, az = rng.gauss(0, 0.04), rng.gauss(0, 0.04), rng.gauss(0.05, 0.04)
            elif t_hit <= t < t_hit + 0.05:
                ax += rng.uniform(5.5, 9.0)
                az += rng.uniform(4.5, 7.5)
            elif t >= t_hit + 0.05:
                # Lying face up/tilted still on ground
                ax = rng.gauss(0.75, 0.02)
                ay = rng.gauss(0.10, 0.02)
                az = rng.gauss(0.65, 0.02)

        samples.append({
            "t": round(t, 3),
            "ax": round(ax, 3),
            "ay": round(ay, 3),
            "az": round(az, 3),
        })
    return samples


REPLAY_SCENARIOS = [
    {"id": "impact_2w", "label": "2W High-Speed Impact", "expected_crash": True, "note": "Synthetic frontal impulse + bike tilt to ground"},
    {"id": "rollover_4w", "label": "4W Vehicle Rollover", "expected_crash": True, "note": "Synthetic multi-peak tumble + inverted rest"},
    {"id": "pothole_rural", "label": "Deep Rural Pothole", "expected_crash": False, "note": "Sharp vertical jolt followed by continued driving vibration"},
    {"id": "speed_breaker", "label": "Speed Breaker", "expected_crash": False, "note": "Double vertical bump under crash peak threshold"},
    {"id": "hard_brake", "label": "Emergency Hard Brake", "expected_crash": False, "note": "Sustained ~1.2g deceleration without impact spike"},
    {"id": "phone_drop", "label": "Phone Drop (Known Edge Case)", "expected_crash": False, "note": "Free-fall + concrete spike + stillness — illustrates honest false-positive risk"},
]


def get_replay_bundle() -> dict:
    cfg = load_crash_config()
    traces = []
    for meta in REPLAY_SCENARIOS:
        samples = generate_synthetic_trace(meta["id"], seed=2027, hz=cfg["sample_rate_hz"])
        evaluation = detect_crash_trace(samples, cfg)
        traces.append({
            **meta,
            "synthetic_disclaimer": "Modeled synthetic waveform — not physical crash-test telemetry.",
            "detector_result": evaluation,
            "samples": samples,
        })
    return {"config": cfg, "traces": traces}
