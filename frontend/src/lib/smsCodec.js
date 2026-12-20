/** Mirrors backend/services/sms_codec.py for instant 100% offline SMS generation. */

export const MAX_GSM7_SEPTETS = 160;
const PACKET_MAGIC = 'RS27';
const VALID_SEVERITIES = new Set(['CR', 'MD', 'MN']);
const VALID_MECHANISMS = new Set(['2W', '4W', 'HV', 'PED', 'OTH']);
const VALID_FLAGS = new Set(['UNC', 'NBR', 'BLD', 'SPN', 'BRN', 'FRC', 'TRP', 'FIR', 'CHD']);
const VALID_BLOOD_GROUPS = new Set(['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-', 'UNK']);

const GSM7_SINGLE = new Set(
  "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 @£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./:;<=>?¡ÄÖÑÜ§¿äöñüà"
);
const GSM7_EXT = new Set('^{}\\[~]|€\f');

const ALLERGY_SHORT = {
  penicillin: 'PCN',
  sulfa: 'SLF',
  sulfonamide: 'SLF',
  aspirin: 'ASA',
  ibuprofen: 'NSAID',
  latex: 'LTX',
  none: 'NONE',
};

export function gsm7SeptetCount(text) {
  let septets = 0;
  let pure = true;
  for (const ch of text) {
    if (GSM7_SINGLE.has(ch)) septets += 1;
    else if (GSM7_EXT.has(ch)) septets += 2;
    else {
      pure = false;
      septets += 2;
    }
  }
  return { septets, pure };
}

function sanitizeToken(raw, maxLen) {
  return String(raw || '')
    .trim()
    .toUpperCase()
    .replace(/[^A-Z0-9+/\- ]+/g, '')
    .replace(/\s+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, maxLen);
}

function normalizeAllergy(raw) {
  const txt = String(raw || '').trim().toLowerCase();
  if (!txt) return 'NONE';
  if (ALLERGY_SHORT[txt]) return ALLERGY_SHORT[txt];
  const parts = txt.split(/[,;/]+/).map((p) => p.trim()).filter(Boolean);
  const out = [];
  for (const p of parts) {
    const tok = ALLERGY_SHORT[p] || sanitizeToken(p, 8);
    if (tok && !out.includes(tok)) out.push(tok);
  }
  return (out.join(',') || 'NONE').slice(0, 16);
}

export function encodeSmsPacket({
  lat,
  lng,
  severity = 'CR',
  mechanism = '2W',
  flags = [],
  victim_count = 1,
  blood_group = 'UNK',
  allergy = '',
  landmark = '',
  timestamp,
  smsRecipient = '',
}) {
  const sev = VALID_SEVERITIES.has(severity) ? severity : 'CR';
  const mech = VALID_MECHANISMS.has(mechanism) ? mechanism : 'OTH';
  const bg = VALID_BLOOD_GROUPS.has(blood_group) ? blood_group : 'UNK';
  const cleanFlags = [...new Set(flags.map((f) => String(f).toUpperCase()).filter((f) => VALID_FLAGS.has(f)))];
  const cnt = Math.max(1, Math.min(99, parseInt(victim_count, 10) || 1));
  const cntTok = cnt <= 9 ? `N${cnt}` : 'N9+';
  const ts = Number.isFinite(timestamp) ? Math.floor(timestamp) : Math.floor(Date.now() / 1000);

  const prefix = `SOS! https://maps.google.com/?q=${Number(lat).toFixed(4)},${Number(lng).toFixed(4)} `;
  let aTok = normalizeAllergy(allergy);
  let lTok = sanitizeToken(landmark, 24);
  const keptFlags = [...cleanFlags];
  const truncated = [];

  const build = () => {
    const fTok = keptFlags.length ? keptFlags.join(',') : 'NONE';
    const fields = [PACKET_MAGIC, sev, mech, fTok, cntTok, `BG:${bg}`, `A:${aTok}`];
    if (lTok) fields.push(`L:${lTok}`);
    fields.push(String(ts));
    return prefix + fields.join(';');
  };

  let packet = build();
  let stats = gsm7SeptetCount(packet);

  while ((stats.septets > MAX_GSM7_SEPTETS || !stats.pure) && lTok) {
    lTok = lTok.slice(0, -1).replace(/-+$/, '');
    if (!truncated.includes('landmark')) truncated.push('landmark');
    packet = build();
    stats = gsm7SeptetCount(packet);
  }
  while (stats.septets > MAX_GSM7_SEPTETS && aTok && aTok !== 'NONE') {
    aTok = aTok.slice(0, -1).replace(/[,\-]+$/, '') || 'NONE';
    if (!truncated.includes('allergy')) truncated.push('allergy');
    packet = build();
    stats = gsm7SeptetCount(packet);
  }
  while (stats.septets > MAX_GSM7_SEPTETS && keptFlags.length > 1) {
    keptFlags.pop();
    if (!truncated.includes('flags')) truncated.push('flags');
    packet = build();
    stats = gsm7SeptetCount(packet);
  }
  if (!stats.pure) {
    packet = [...packet].filter((ch) => GSM7_SINGLE.has(ch)).join('');
    stats = gsm7SeptetCount(packet);
  }

  const cleanRecipient = String(smsRecipient || '').replace(/[^\d+]/g, '');
  return {
    packet,
    septetCount: stats.septets,
    maxSeptets: MAX_GSM7_SEPTETS,
    fitsSingleSms: stats.pure && stats.septets <= MAX_GSM7_SEPTETS,
    truncatedFields: truncated,
    smsUri: `sms:${cleanRecipient}?body=${encodeURIComponent(packet)}`,
  };
}
