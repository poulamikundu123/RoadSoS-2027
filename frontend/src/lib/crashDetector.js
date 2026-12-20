/** Mirrors backend/services/crash_detector.py using shared crash_detector_config.json. */

export const DEFAULT_CRASH_CONFIG = {
  sample_rate_hz: 50,
  impact_peak_g: 4.2,
  min_sustained_samples: 3,
  sustained_g: 2.6,
  jerk_threshold_g_per_s: 85.0,
  post_impact_window_s: 2.0,
  post_impact_still_std_g: 0.45,
  post_impact_min_tilt_deg: 35.0,
  cancel_countdown_seconds: 15,
};

export function detectCrashTrace(samples, cfg = DEFAULT_CRASH_CONFIG) {
  if (!samples || samples.length < 5) {
    return { triggered: false, peak_g: 0, max_jerk_g_s: 0, reason: 'insufficient_samples' };
  }
  const mags = samples.map((s) => Math.sqrt(s.ax * s.ax + s.ay * s.ay + s.az * s.az));
  let peakG = 0;
  let peakIdx = 0;
  for (let i = 0; i < mags.length; i += 1) {
    if (mags[i] > peakG) {
      peakG = mags[i];
      peakIdx = i;
    }
  }
  let maxJerk = 0;
  for (let i = 1; i < samples.length; i += 1) {
    const dt = Math.max(1e-3, samples[i].t - samples[i - 1].t);
    const jerk = Math.abs(mags[i] - mags[i - 1]) / dt;
    if (jerk > maxJerk) maxJerk = jerk;
  }
  const sustained = mags.filter((m) => m >= cfg.sustained_g).length;
  const stage1 =
    peakG >= cfg.impact_peak_g &&
    (sustained >= cfg.min_sustained_samples || maxJerk >= cfg.jerk_threshold_g_per_s);
  if (!stage1) {
    return {
      triggered: false,
      peak_g: Number(peakG.toFixed(2)),
      max_jerk_g_s: Number(maxJerk.toFixed(1)),
      sustained_samples: sustained,
      reason: 'below_impact_threshold',
    };
  }

  const preEnd = Math.max(1, Math.min(peakIdx, cfg.sample_rate_hz));
  let bx = 0, by = 0, bz = 0;
  for (let i = 0; i < preEnd; i += 1) {
    bx += samples[i].ax;
    by += samples[i].ay;
    bz += samples[i].az;
  }
  bx /= preEnd; by /= preEnd; bz /= preEnd;
  const bNorm = Math.sqrt(bx * bx + by * by + bz * bz) || 1;

  const tPeak = samples[peakIdx].t;
  const post = [];
  for (let i = peakIdx; i < samples.length; i += 1) {
    if (samples[i].t >= tPeak + 0.4 && samples[i].t <= tPeak + 0.4 + cfg.post_impact_window_s) {
      post.push({ s: samples[i], m: mags[i] });
    }
  }
  if (post.length < 5) {
    return {
      triggered: true,
      peak_g: Number(peakG.toFixed(2)),
      max_jerk_g_s: Number(maxJerk.toFixed(1)),
      sustained_samples: sustained,
      reason: 'impact_detected_short_tail',
    };
  }

  const meanM = post.reduce((acc, x) => acc + x.m, 0) / post.length;
  const postStd = Math.sqrt(post.reduce((acc, x) => acc + (x.m - meanM) ** 2, 0) / post.length);

  let px = 0, py = 0, pz = 0;
  for (const item of post) {
    px += item.s.ax; py += item.s.ay; pz += item.s.az;
  }
  px /= post.length; py /= post.length; pz /= post.length;
  const pNorm = Math.sqrt(px * px + py * py + pz * pz) || 1;
  const cosAng = Math.max(-1, Math.min(1, (bx * px + by * py + bz * pz) / (bNorm * pNorm)));
  const tiltDeg = (Math.acos(cosAng) * 180) / Math.PI;

  const triggered = postStd <= cfg.post_impact_still_std_g || tiltDeg >= cfg.post_impact_min_tilt_deg;
  return {
    triggered,
    peak_g: Number(peakG.toFixed(2)),
    max_jerk_g_s: Number(maxJerk.toFixed(1)),
    sustained_samples: sustained,
    post_std_g: Number(postStd.toFixed(3)),
    tilt_deg: Number(tiltDeg.toFixed(1)),
    reason: triggered ? 'crash_signature_matched' : 'filtered_continued_motion',
  };
}
