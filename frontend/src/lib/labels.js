/** Plain-English display helpers so raw database codes never appear in the UI. */

export const FACILITY_TYPE_LABELS = {
  trauma_center: 'Trauma center',
  hospital: 'Hospital',
  chc: 'Community health center (CHC)',
  phc: 'Primary clinic (PHC)',
  blood_bank: 'Blood bank',
  police: 'Police station',
  fire: 'Fire station',
  ambulance_hub: 'Ambulance stand',
  defibrillator: 'Heart defibrillator (AED)',
};

export const TRAUMA_TIER_LABELS = {
  level_1: 'Major trauma center (Level 1)',
  level_2: 'Trauma center (Level 2)',
  level_3: 'Basic trauma center (Level 3)',
  district_hq: 'District hospital',
  chc: 'Community health center (CHC)',
  phc: 'Primary clinic (PHC)',
  none: 'Not a hospital',
};

export const TRAUMA_TIER_SHORT = {
  level_1: 'Level 1 trauma',
  level_2: 'Level 2 trauma',
  level_3: 'Level 3 trauma',
  district_hq: 'District hospital',
  chc: 'CHC',
  phc: 'PHC',
  none: '—',
};

export const VERIFICATION_LABELS = {
  pending: 'Waiting for approval',
  verified: 'Approved',
  reverify: 'Upgrade under review',
  rejected: 'Not approved',
  revoked: 'Access paused',
};

export const INCIDENT_STATUS_LABELS = {
  reported: 'Waiting for hospital',
  accepted: 'Hospital accepted',
  bay_ready: 'Room ready',
  arrived: 'Patient arrived',
  resolved: 'Completed',
  false_alarm: 'False alarm',
  cancelled: 'Cancelled',
};

export const ROLE_LABELS = {
  citizen: 'Rider',
  facility: 'Hospital',
  admin: 'Coordinator',
  guest: 'Guest',
};

export const CHECKLIST_TAG_LABELS = {
  BAY: 'Emergency room',
  DECON: 'Burn & smoke prep',
  AIRWAY: 'Breathing kit',
  BLOOD: 'Blood bank',
  SPINE: 'Neck & spine support',
  CRUSH: 'Trapped injury',
  PEDS: 'Child care team',
  BURN: 'Burn care',
  ORTHO: 'Bone / X-ray team',
  SURGE: 'Multiple patients',
  STD: 'Standard intake',
};

export const SCENARIO_INFO = {
  impact_2w: {
    label: 'Bike crash',
    desc: 'A hard hit and bike tipping over — starts the 15-second warning.',
  },
  rollover_4w: {
    label: 'Car rollover',
    desc: 'Rolling impact ending upside down — starts the 15-second warning.',
  },
  pothole_rural: {
    label: 'Big pothole',
    desc: 'Sharp bump while you keep riding — usually ignored.',
  },
  speed_breaker: {
    label: 'Speed bump',
    desc: 'Normal double bump on a road — safely ignored.',
  },
  hard_brake: {
    label: 'Hard brake',
    desc: 'Sudden stop without a crash — safely ignored.',
  },
  gravel_vibration: {
    label: 'Rough gravel road',
    desc: 'Constant shaking on unpaved roads can sometimes look like a crash.',
  },
  phone_drop: {
    label: 'Dropped phone',
    desc: 'Can feel like a crash — tap cancel within 15 seconds if you are fine.',
  },
};

export const AUDIT_ACTION_LABELS = {
  admin_facility_created: 'Added hospital',
  admin_facility_updated: 'Updated hospital',
  facility_approve: 'Approved hospital',
  facility_reject: 'Rejected hospital',
  facility_revoke: 'Paused hospital access',
  facility_registered_pending: 'New hospital signed up',
  facility_tier_reverify_requested: 'Requested care-level upgrade',
  facility_self_updated: 'Updated hospital details',
  admin_incident_created: 'Logged crash alert',
  admin_incident_assigned: 'Assigned hospital',
  admin_incident_resolved: 'Marked completed',
  admin_incident_false_alarm: 'Marked false alarm',
  admin_incident_cancelled: 'Cancelled alert',
};

export const TARGET_TYPE_LABELS = {
  facility: 'Hospital',
  incident: 'Alert',
  user: 'Account',
};

export const PLAIN_FAILURE_LIMITS = {
  'Night / Low Visibility': {
    condition: 'Night or dark roads',
    limitation: 'It can be hard to spot heavy bleeding or landmarks, and bright screens are harder to read.',
    mitigation: 'High-contrast steps, automatic map location, and extra buffer added to night drive times.',
  },
  'Rain / Wet Screen': {
    condition: 'Rain or wet screen',
    limitation: 'Wet screens miss taps, pockets soften motion readings, and ambulances move slower.',
    mitigation: 'Big buttons, optional read-aloud steps, and slower rain drive-time estimates.',
  },
  'Rural Unpaved / Gravel Roads': {
    condition: 'Rough or unpaved roads',
    limitation: 'Steady shaking can sometimes trigger a false crash alert.',
    mitigation: 'Checks for stillness after a bump, gives you 15 seconds to cancel, and openly reports the rate below.',
  },
  'Zero 2G / 4G Coverage': {
    condition: 'No mobile signal at all',
    limitation: 'Neither internet alerts nor text messages can leave your phone in a dead zone.',
    mitigation: 'Offline first-aid steps still open right away, and your alert saves to send as soon as signal returns.',
  },
  'Loose Phone / Phone Drop': {
    condition: 'Dropped phone',
    limitation: 'Dropping a phone on a hard road creates a sudden hit followed by stillness, just like a crash.',
    mitigation: 'Shown honestly in the test results above; the 15-second cancel screen stops accidental alerts.',
  },
  'Mobile Browser Backgrounding': {
    condition: 'Phone locked or screen off',
    limitation: 'Phone browsers pause motion sensors when locked or in battery-saver mode.',
    mitigation: 'Auto crash alert works while this page is open. A full background phone app is planned next.',
  },
  'Stale Facility Status': {
    condition: 'Outdated hospital status',
    limitation: 'If a busy hospital forgets to mark itself Full, the map could still point you there.',
    mitigation: 'Shows when status was last updated, lets coordinators override it, and plans official registry links later.',
  },
  'Regional TTS Voice Packs': {
    condition: 'Read-aloud voices on some phones',
    limitation: 'Some phones do not have built-in voices for every language when offline.',
    mitigation: 'Written first-aid cards always work offline, and the app lets you know if read-aloud is unavailable.',
  },
};

export function humanizeCode(value) {
  if (!value) return '—';
  const s = String(value).replace(/[_-]+/g, ' ').trim();
  return s.charAt(0).toUpperCase() + s.slice(1);
}

export function formatFacilityType(code) {
  return FACILITY_TYPE_LABELS[code] || humanizeCode(code);
}

export function formatTraumaTier(code, short = false) {
  if (!code) return '—';
  return (short ? TRAUMA_TIER_SHORT[code] : TRAUMA_TIER_LABELS[code]) || humanizeCode(code);
}

export function formatVerificationStatus(code) {
  return VERIFICATION_LABELS[code] || humanizeCode(code);
}

export function formatIncidentStatus(code) {
  return INCIDENT_STATUS_LABELS[code] || humanizeCode(code);
}

export function formatRole(code) {
  return ROLE_LABELS[code] || humanizeCode(code);
}

export function formatChecklistTag(code) {
  return CHECKLIST_TAG_LABELS[code] || humanizeCode(code);
}

export function formatAuditAction(code) {
  return AUDIT_ACTION_LABELS[code] || humanizeCode(code);
}

export function formatTargetType(code) {
  return TARGET_TYPE_LABELS[code] || humanizeCode(code);
}

export function formatMissingCapability(raw) {
  const s = String(raw || '').trim();
  if (s === '24x7 ER') return '24/7 emergency room';
  if (s === 'CT scan') return 'CT scan';
  if (s === 'blood bank') return 'blood bank';
  const tierMatch = s.match(/^trauma tier \((.+)\)$/i);
  if (tierMatch) {
    const tierCode = tierMatch[1].trim().toLowerCase();
    const tierName = formatTraumaTier(tierCode, true);
    return tierCode === 'none' ? 'emergency trauma care' : `full trauma care (only ${tierName})`;
  }
  return s;
}

export function formatRoutingSummary(routing) {
  if (!routing) return '';
  const { nearest, recommended, secondary_transfer_avoided: avoided, extra_eta_min: extraEta } = routing;
  if (!nearest && !recommended) {
    return 'No approved hospitals are listed in this area yet. Call 108 or 112 right away.';
  }
  if (!recommended) {
    return 'All nearby hospitals are currently marked full or paused. Call 108 or 112 right away.';
  }
  if (nearest && recommended.id === nearest.id) {
    const missing = (recommended.missing_capabilities || []).map(formatMissingCapability);
    if (missing.length > 0) {
      return `${recommended.name} is the closest open option, though it lacks: ${missing.join(', ')}.`;
    }
    return `${recommended.name} is the closest hospital and has everything needed for these injuries.`;
  }
  if (avoided && nearest) {
    if (!nearest.is_accepting) {
      return `Skipped ${nearest.name} because it is marked full. Sent you to ${recommended.name} (+${extraEta} min).`;
    }
    const missing = (nearest.missing_capabilities || []).map(formatMissingCapability);
    const missingText = missing.length > 0 ? ` — missing ${missing.join(', ')}` : '';
    return `Skipped ${nearest.name}${missingText} so the patient does not need a second transfer. ${recommended.name} adds ${extraEta} min.`;
  }
  return `${recommended.name} is the best open match (about ${recommended.eta_min} min away).`;
}

export function formatLocalTime(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return d.toLocaleString('en-IN', {
    day: 'numeric',
    month: 'short',
    hour: 'numeric',
    minute: '2-digit',
  });
}

export function formatFlagList(flags, flagLabels = {}) {
  if (!flags || flags.length === 0) return 'None';
  return flags.map((code) => flagLabels[code] || code).join(', ');
}
