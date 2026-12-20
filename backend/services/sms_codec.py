"""Hybrid 160-septet GSM-7 SMS packet codec for offline 2G emergency relay.

Wire format (strict 1-septet GSM 03.38 characters only — ';' not '|'):
  SOS! https://maps.google.com/?q=<lat>,<lng> RS27;<SEV>;<MECH>;<FLAGS>;N<COUNT>;BG:<BLOOD>;A:<ALLERGY>[;L:<LANDMARK>];<UNIX_TS>

Notes:
- '|' takes 2 septets in GSM-7 extension tables, so we intentionally use ';'.
- Guaranteed <= 160 GSM-7 septets (fits inside a single standard SMS segment).
- Human-readable (family taps the Google Maps link) AND machine-parseable by /facility.
- Corrupt/truncated SMS never raises; decoder returns parsed=False with raw_text.
"""

from __future__ import annotations

import re
import time
from typing import Optional
from urllib.parse import quote

MAX_GSM7_SEPTETS = 160
PACKET_MAGIC = "RS27"

VALID_SEVERITIES = {"CR", "MD", "MN"}
VALID_MECHANISMS = {"2W", "4W", "HV", "PED", "OTH"}
VALID_FLAGS = {"UNC", "NBR", "BLD", "SPN", "BRN", "FRC", "TRP", "FIR", "CHD"}
VALID_BLOOD_GROUPS = {"A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-", "UNK"}

# Standard GSM 03.38 default 7-bit alphabet (subset strictly ASCII 1-septet safe chars)
GSM7_SINGLE_CHARS = set(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    " @£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./:;<=>?¡ÄÖÑÜ§¿äöñüà"
)
# Characters that trigger escape sequences (2 septets each in GSM-7)
GSM7_EXT_CHARS = set("^{}\\[~]|€\f")

ALLERGY_SHORTHAND = {
    "penicillin": "PCN",
    "sulfa": "SLF",
    "sulfonamide": "SLF",
    "aspirin": "ASA",
    "ibuprofen": "NSAID",
    "latex": "LTX",
    "none": "NONE",
}
ALLERGY_EXPAND = {
    "PCN": "Penicillin",
    "SLF": "Sulfa",
    "ASA": "Aspirin",
    "NSAID": "NSAIDs",
    "LTX": "Latex",
    "NONE": "None",
}

MAPS_COORD_RE = re.compile(r"q=(-?\d{1,2}(?:\.\d+)?),(-?\d{1,3}(?:\.\d+)?)")
TS_RE = re.compile(r"^\d{9,11}$")
COUNT_RE = re.compile(r"^N(\d{1,2})(\+?)$")


def gsm7_septet_count(text: str) -> tuple[int, bool]:
    """Return (septet_count, is_pure_gsm7). Non-GSM-7 chars would force UCS-2 (70-char SMS!)."""
    septets = 0
    pure = True
    for ch in text:
        if ch in GSM7_SINGLE_CHARS:
            septets += 1
        elif ch in GSM7_EXT_CHARS:
            septets += 2
        else:
            pure = False
            septets += 2
    return septets, pure


def _sanitize_token(raw: str, max_len: int) -> str:
    """Restrict free text to clean 1-septet uppercase ASCII tokens without delimiters."""
    upper = raw.strip().upper()
    cleaned = re.sub(r"[^A-Z0-9+/\- ]+", "", upper)
    cleaned = re.sub(r"\s+", "-", cleaned).strip("-")
    return cleaned[:max_len]


def normalize_allergy_token(raw: str) -> str:
    if not raw or not raw.strip():
        return "NONE"
    low = raw.strip().lower()
    if low in ALLERGY_SHORTHAND:
        return ALLERGY_SHORTHAND[low]
    # Support comma-separated allergies using first short code(s)
    parts = [p.strip() for p in re.split(r"[,;/]+", low) if p.strip()]
    tokens = []
    for part in parts:
        tok = ALLERGY_SHORTHAND.get(part) or _sanitize_token(part, 8)
        if tok and tok not in tokens:
            tokens.append(tok)
    joined = ",".join(tokens) if tokens else "NONE"
    return joined[:16]


def normalize_flags(flags: list[str]) -> list[str]:
    seen: list[str] = []
    for f in flags:
        code = str(f).strip().upper()
        if code in VALID_FLAGS and code not in seen:
            seen.append(code)
    return seen


def encode_sms_packet(
    *,
    lat: float,
    lng: float,
    severity: str = "CR",
    mechanism: str = "2W",
    flags: Optional[list[str]] = None,
    victim_count: int = 1,
    blood_group: str = "UNK",
    allergy: str = "",
    landmark: str = "",
    timestamp: Optional[int] = None,
) -> dict:
    """Encode an emergency crash event into <=160 single-septet GSM-7 SMS text."""
    sev = severity.strip().upper()
    if sev not in VALID_SEVERITIES:
        sev = "CR"
    mech = mechanism.strip().upper()
    if mech not in VALID_MECHANISMS:
        mech = "OTH"
    clean_flags = normalize_flags(flags or [])
    bg = blood_group.strip().upper()
    if bg not in VALID_BLOOD_GROUPS:
        bg = "UNK"
    count = max(1, min(99, int(victim_count)))
    count_tok = f"N{count}" if count <= 9 else "N9+"
    ts = int(timestamp if timestamp is not None else time.time())

    # 4 decimal places ~= 11 m accuracy (plenty for roadside rescue, compact length)
    coord_prefix = f"SOS! https://maps.google.com/?q={float(lat):.4f},{float(lng):.4f} "
    flag_tok = ",".join(clean_flags) if clean_flags else "NONE"
    allergy_tok = normalize_allergy_token(allergy)
    landmark_tok = _sanitize_token(landmark, 24) if landmark and landmark.strip() else ""

    truncated: list[str] = []

    def _build(a_tok: str, l_tok: str, f_tok: str) -> str:
        fields = [PACKET_MAGIC, sev, mech, f_tok, count_tok, f"BG:{bg}", f"A:{a_tok}"]
        if l_tok:
            fields.append(f"L:{l_tok}")
        fields.append(str(ts))
        return coord_prefix + ";".join(fields)

    packet = _build(allergy_tok, landmark_tok, flag_tok)
    septets, pure = gsm7_septet_count(packet)

    # Trim optional fields first: landmark -> allergy -> excess trailing flags
    while (septets > MAX_GSM7_SEPTETS or not pure) and landmark_tok:
        landmark_tok = landmark_tok[:-1].rstrip("-")
        if "landmark" not in truncated:
            truncated.append("landmark")
        packet = _build(allergy_tok, landmark_tok, flag_tok)
        septets, pure = gsm7_septet_count(packet)

    while septets > MAX_GSM7_SEPTETS and allergy_tok not in ("", "NONE"):
        allergy_tok = allergy_tok[:-1].rstrip(",-")
        if not allergy_tok:
            allergy_tok = "NONE"
        if "allergy" not in truncated:
            truncated.append("allergy")
        packet = _build(allergy_tok, landmark_tok, flag_tok)
        septets, pure = gsm7_septet_count(packet)

    if septets > MAX_GSM7_SEPTETS and len(clean_flags) > 3:
        kept = list(clean_flags)
        while septets > MAX_GSM7_SEPTETS and len(kept) > 1:
            kept.pop()
            if "flags" not in truncated:
                truncated.append("flags")
            packet = _build(allergy_tok, landmark_tok, ",".join(kept))
            septets, pure = gsm7_septet_count(packet)

    # Safety assertion: guarantee pure 1-septet GSM-7 and <= 160 septets
    if not pure:
        packet = "".join(ch for ch in packet if ch in GSM7_SINGLE_CHARS)
        septets, pure = gsm7_septet_count(packet)

    return {
        "packet": packet,
        "septet_count": septets,
        "max_septets": MAX_GSM7_SEPTETS,
        "fits_single_sms": pure and septets <= MAX_GSM7_SEPTETS,
        "sms_uri_template": f"sms:?body={quote(packet, safe='')}",
        "truncated_fields": truncated,
    }


def decode_sms_packet(raw_text: str) -> dict:
    """Safely parse any RS27;... SMS body; never raises on corrupted/partial input."""
    text = (raw_text or "").strip()
    warnings: list[str] = []

    lat: Optional[float] = None
    lng: Optional[float] = None
    coord_match = MAPS_COORD_RE.search(text)
    if coord_match:
        try:
            cand_lat = float(coord_match.group(1))
            cand_lng = float(coord_match.group(2))
            if -90.0 <= cand_lat <= 90.0 and -180.0 <= cand_lng <= 180.0:
                lat, lng = cand_lat, cand_lng
            else:
                warnings.append("Coordinates out of valid range.")
        except ValueError:
            warnings.append("Could not parse GPS coordinates.")

    marker_idx = text.find(f"{PACKET_MAGIC};")
    if marker_idx == -1:
        warnings.append("Missing RS27 packet marker — displaying raw text safely.")
        return {
            "parsed": False,
            "raw_text": text,
            "lat": lat,
            "lng": lng,
            "severity": None,
            "mechanism": None,
            "flags": [],
            "victim_count": None,
            "blood_group": None,
            "allergy": None,
            "landmark": None,
            "timestamp": None,
            "warnings": warnings,
        }

    # Stop at whitespace/newline if trailing SMS carrier text exists
    segment = text[marker_idx:].splitlines()[0].strip()
    parts = [p.strip() for p in segment.split(";")]

    if len(parts) < 5:
        warnings.append("Truncated RS27 packet (too few fields).")
        return {
            "parsed": False,
            "raw_text": text,
            "lat": lat,
            "lng": lng,
            "severity": None,
            "mechanism": None,
            "flags": [],
            "victim_count": None,
            "blood_group": None,
            "allergy": None,
            "landmark": None,
            "timestamp": None,
            "warnings": warnings,
        }

    severity = parts[1].upper() if len(parts) > 1 and parts[1].upper() in VALID_SEVERITIES else None
    if severity is None:
        warnings.append("Unknown severity code.")

    mechanism = parts[2].upper() if len(parts) > 2 and parts[2].upper() in VALID_MECHANISMS else "OTH"
    if len(parts) > 2 and parts[2].upper() not in VALID_MECHANISMS:
        warnings.append(f"Unknown mechanism '{parts[2]}'; defaulted to OTH.")

    raw_flags = parts[3].upper() if len(parts) > 3 else ""
    flags: list[str] = []
    if raw_flags and raw_flags != "NONE":
        for tok in raw_flags.split(","):
            t = tok.strip()
            if t in VALID_FLAGS:
                if t not in flags:
                    flags.append(t)
            elif t:
                warnings.append(f"Ignored unrecognized flag '{t}'.")

    victim_count: Optional[int] = None
    blood_group: Optional[str] = None
    allergy: Optional[str] = None
    landmark: Optional[str] = None
    timestamp: Optional[int] = None

    for part in parts[4:]:
        if not part:
            continue
        up = part.upper()
        cnt_m = COUNT_RE.match(up)
        if cnt_m and victim_count is None:
            victim_count = int(cnt_m.group(1))
            if cnt_m.group(2) == "+" and victim_count < 10:
                victim_count = 10
        elif up.startswith("BG:"):
            cand_bg = up[3:]
            if cand_bg in VALID_BLOOD_GROUPS:
                blood_group = cand_bg
            else:
                warnings.append(f"Unknown blood group '{cand_bg}'.")
        elif up.startswith("A:"):
            raw_a = up[2:]
            if raw_a == "NONE" or not raw_a:
                allergy = "None"
            else:
                expanded = [ALLERGY_EXPAND.get(t, t) for t in raw_a.split(",") if t]
                allergy = ", ".join(expanded)
        elif up.startswith("L:"):
            landmark = part[2:].replace("-", " ").strip()
        elif TS_RE.match(up):
            timestamp = int(up)
        else:
            warnings.append(f"Unrecognized segment '{part}'.")

    if lat is None or lng is None:
        warnings.append("No GPS coordinates found in SMS text.")
    if victim_count is None:
        victim_count = 1
        warnings.append("Victim count missing; defaulted to 1.")

    parsed_ok = severity is not None
    return {
        "parsed": parsed_ok,
        "raw_text": text,
        "lat": lat,
        "lng": lng,
        "severity": severity,
        "mechanism": mechanism,
        "flags": flags,
        "victim_count": victim_count,
        "blood_group": blood_group or "UNK",
        "allergy": allergy or "None",
        "landmark": landmark,
        "timestamp": timestamp,
        "warnings": warnings,
    }
