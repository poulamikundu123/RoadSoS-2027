# RoadSoS Backend API Contract

> **Base URL (local):** `http://127.0.0.1:8000`  
> **Interactive OpenAPI Docs:** `http://127.0.0.1:8000/docs` · Schema: `/openapi.json`  
> **Database:** Single-file SQLite (`backend/data/roadsos.db`, WAL mode, `foreign_keys=ON`). Pre-seeded with **370 curated OSM + government referral facilities** (Odisha NH-16, Malda, Siliguri — 40 km radii) and two generic local demo logins (`admin@roadsos.com`, `hospital@roadsos.com`).

---

## Global Conventions

- **Auth:** `Authorization: Bearer <access_token>` header **or** `HttpOnly; SameSite=Lax` cookie (`roadsos_session`).
- **Roles:** `citizen` · `facility` · `admin`. Citizen emergency endpoints are **100% guest-first** (no auth required).
- **Error Envelope:**
  ```json
  { "success": false, "error": "Human-readable message", "status_code": 403 }
  ```
- **Enums:**
  - `severity`: `"CR"` (Critical) · `"MD"` (Moderate) · `"MN"` (Minor)
  - `mechanism`: `"2W"` · `"4W"` · `"HV"` · `"PED"` · `"OTH"`
  - `flags`: `"UNC"`, `"NBR"`, `"BLD"`, `"SPN"`, `"BRN"`, `"FRC"`, `"TRP"`, `"FIR"`, `"CHD"`
  - `blood_group`: `"A+"`, `"A-"`, `"B+"`, `"B-"`, `"AB+"`, `"AB-"`, `"O+"`, `"O-"`, `"UNK"`
  - `trauma_tier`: `"level_1"`, `"level_2"`, `"level_3"`, `"district_hq"`, `"chc"`, `"phc"`, `"none"`
  - `facility_type`: `"trauma_center"`, `"hospital"`, `"chc"`, `"phc"`, `"blood_bank"`, `"police"`, `"fire"`, `"ambulance_hub"`, `"defibrillator"`
  - `verification_status`: `"pending"`, `"verified"`, `"reverify"`, `"rejected"`, `"revoked"`
  - `incident.status`: `"reported"`, `"accepted"`, `"bay_ready"`, `"arrived"`, `"resolved"`, `"false_alarm"`
  - `weather_context`: `"clear_day"` (1.00×), `"night"` (0.80×), `"rain"` (0.70×), `"night_rain"` (0.60×) — *heuristic multipliers, not live traffic*
  - `lang`: `"en"`, `"hi"`, `"or"`

---

## 1. Auth & Onboarding (`/api/auth`)

| Method | Path | Auth | Notes |
|---|---|---|---|
| `POST` | `/api/auth/register-citizen` | Public | Body: `{ email, password (≥8), full_name, phone? }` → `201 AuthResponseOut` |
| `POST` | `/api/auth/register-facility` | Public | Self-registers hospital/trauma center/blood bank. **Always starts `pending`** (blocked from alerts until approved). Body: `{ email, password, contact_name, contact_phone?, facility_name, facility_type, trauma_tier, has_24x7_er, has_ct_scan, has_blood_bank, service_radius_km (5–50), lat, lng, facility_phone?, address? }` → `201 AuthResponseOut` |
| `POST` | `/api/auth/login` | Public | Body: `{ email, password }` → `200 AuthResponseOut` |
| `POST` | `/api/auth/logout` | Public | Clears session cookie |
| `GET` | `/api/auth/me` | Any logged-in | Returns `UserOut` (includes nested `facility` if `role="facility"`) |
| `GET` | `/api/auth/demo-accounts` | Public (dev only) | Returns `404` when `APP_ENV=production` |

---

## 2. Public / Guest-First Emergency Endpoints (`/api`)

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/health` | Status, DB dialect, row counts, optional integrations (`osrm_enabled`, `twilio_enabled`, `llm_enabled`), `frontend_built` |
| `GET` | `/api/facilities/nearby?lat&lng&radius_km=35&facility_type=&include_diverting=true&limit=50` | Verified/reverify facilities only; returns `distance_km` (road-factor) and `straight_line_km` |
| `POST` | `/api/routing/recommend` | Body: `{ lat, lng, severity, flags[], weather_context, offline }`. Returns `{ nearest, recommended, secondary_transfer_avoided, extra_eta_min, explanation, diverting_skipped_count, candidates[], eta_disclaimer }` |
| `POST` | `/api/sms/encode` | Body: `{ lat, lng, severity, mechanism, flags[], victim_count, blood_group, allergy, landmark, timestamp? }` → `{ packet, septet_count, max_septets: 160, fits_single_sms, sms_uri_template, truncated_fields[] }` |
| `POST` | `/api/sms/decode` | Body: `{ text }` → `{ parsed, raw_text, lat, lng, severity, mechanism, flags[], victim_count, blood_group, allergy, landmark, timestamp, checklist[], warnings[] }` *(never throws on corrupted SMS)* |
| `POST` | `/api/incidents` | Guest or citizen SOS/auto-crash creation (**no CAPTCHA**). Body: `{ lat, lng, severity, mechanism, flags[], victim_count, source_channel, blood_group, allergies, chronic_conditions, victim_name, reporter_phone?, landmark_note, weather_context }`. Auto-escalates severity if critical flags present; 120s duplicate returns `duplicate: true`; 60s cooldown returns `429`. Returns `201 IncidentCreateOut` |
| `GET` | `/api/triage/protocols?lang=en\|hi\|or` | Offline-cacheable ABC/START protocol cards + `emergency_numbers` + `sources` + `disclaimer` |
| `POST` | `/api/triage/evaluate` | Body: `{ flags[], mechanism, victim_count, lang }` → `{ severity, severity_label, lang, cards[], emergency_numbers, disclaimer }` |
| `GET` | `/api/crash/config` | Shared `DeviceMotion` threshold config (`crash_detector_config.json`) |
| `GET` | `/api/crash/replay-traces` | 6 synthetic modeled traces (`impact_2w`, `rollover_4w`, `pothole_rural`, `speed_breaker`, `hard_brake`, `phone_drop`) + detector results |
| `GET` | `/api/benchmarks` | `{ available, results (from eval_results.json), failure_matrix[], how_to_reproduce }`. *Note: kept publicly readable for offline caching and eval tooling; in the frontend UI, `/benchmarks` (**Test results**) is restricted to `role='admin'`.* |

---

## 3. Citizen Endpoints (`/api/citizen` — `role='citizen'`)

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/citizen/profile` | Own ICE card (`blood_group`, `allergies`, `chronic_conditions`, `ice_contacts[]`) |
| `PUT` | `/api/citizen/profile` | Updates own ICE card (max 5 contacts) |
| `GET` | `/api/citizen/incidents` | Own SOS history only (`reporter_user_id == current_user.id`) |

---

## 4. Facility Desk Endpoints (`/api/facility` — `role='facility'`)

> `pending` / `rejected` / `revoked` facilities can call **only** `GET/PATCH /api/facility/me` and receive **`403`** on all alert routes.  
> `reverify` facilities keep receiving alerts at their previously approved `trauma_tier` while SuperAdmin reviews an upgrade request (`pending_trauma_tier`).

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/facility/me` | Own facility profile & `verification_status` |
| `PATCH` | `/api/facility/me` | Update `is_accepting`, `service_radius_km`, 4 flags, `phone`, `address`. **Raising `trauma_tier` post-approval triggers `reverify` and preserves current live tier.** |
| `GET` | `/api/facility/alerts?include_claimed_by_others=false` | **Progressive privacy:** returns `privacy_scope: "anonymized"` (rounded `approx_lat`/`approx_lng`, NO `victim_name`/`reporter_phone`/`allergies`/`chronic_conditions`) until assigned to this facility (`privacy_scope: "full"`). Blood banks only receive `BLD` or `CR` alerts. |
| `GET` | `/api/facility/alerts/{id}` | Same progressive privacy guarantee; `403` outside coverage radius |
| `POST` | `/api/facility/alerts/{id}/accept` | **Atomic conditional claim.** Fails `409` if facility is `Diverting` or another facility claimed first. Returns unlocked `privacy_scope: "full"` + `pre_arrival_checklist[]` |
| `POST` | `/api/facility/alerts/{id}/status` | Owner only. Valid transitions: `accepted → bay_ready → arrived` (`409` otherwise). Body: `{ status, note? }` |
| `POST` | `/api/facility/sms-intake` | Body: `{ raw_text, create_incident?, auto_accept? }` — decodes pasted 2G `RS27;...` SMS and optionally logs/claims incident |
| `GET` | `/api/facility/alerts/{id}/edar-export` | Owner only (`403` otherwise). Returns eDAR-aligned JSON (`roadsos-edar-draft-v1`) |

---

## 5. SuperAdmin Endpoints (`/api/admin` — `role='admin'`)

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/admin/overview` | District KPIs (active incidents, pending/reverify facilities, accepting/diverting counts, median accept time, secondary transfers avoided) + full `incidents[]` |
| `GET` | `/api/admin/facilities?verification_status=` | List all facilities (incl. pending/rejected/revoked) |
| `POST` | `/api/admin/facilities` | Directly create a facility (`govt_public_list` / `osm_public` / `seed_demo`) |
| `PATCH` | `/api/admin/facilities/{id}` | Edit any field or force `is_accepting` (`reason` required → audit logged) |
| `POST` | `/api/admin/facilities/{id}/decision` | `{ decision: "approve"\|"reject"\|"revoke", trauma_tier?, reason }`. Approving `reverify` promotes `pending_trauma_tier` automatically. |
| `POST` | `/api/admin/incidents` | Manual `108` caller entry (bypasses citizen cooldown; optional `assign_facility_id`) |
| `POST` | `/api/admin/incidents/{id}/assign` | Manual assign/reassign (`{ facility_id, reason }` → audit logged) |
| `POST` | `/api/admin/incidents/{id}/close` | `{ status: "resolved"\|"false_alarm", reason }` → audit logged |
| `GET` | `/api/admin/audit-logs?limit=100` | Immutable governance trail (newest first) |
| `GET` | `/api/admin/edar-bundle` | District-wide eDAR-aligned JSON bundle |

---

## Local Run & Bootstrap Commands

```powershell
# Full one-click setup (venv, deps, 370 curated facilities, eval_results.json,
# optional backend/.env account bootstrap, npm install, and frontend/dist build)
.\setup.bat

# Start dev servers (backend :8000 + Vite :5173) and open browser
.\start.bat

# Stop both servers cleanly
.\stop.bat

# Single-server mobile testing over HTTPS (serves built SPA + /api on :8000)
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
cloudflared tunnel --url http://127.0.0.1:8000

# Run tests (isolated temp SQLite DB)
.\.venv\Scripts\python.exe -m pytest backend\tests -v

# Re-run honest evaluations -> backend/data/eval_results.json
.\.venv\Scripts\python.exe scripts\run_evals.py

# Manually bootstrap custom admin or verified hospital accounts via env vars:
$env:ADMIN_EMAIL="admin@example.org"; $env:ADMIN_PASSWORD="StrongPassword123!"
.\.venv\Scripts\python.exe -m backend.seed --bootstrap-admin

$env:FACILITY_EMAIL="er@example.org"; $env:FACILITY_PASSWORD="StrongPassword123!"
$env:FACILITY_NAME="AIIMS Bhubaneswar Trauma Center"; $env:FACILITY_CONTACT_NAME="AIIMS ER Desk"
.\.venv\Scripts\python.exe -m backend.seed --bootstrap-facility

# Reload curated facilities JSON (idempotent):
.\.venv\Scripts\python.exe -m backend.seed --facilities backend\data\facilities_seed.json
```

> **Shipped demo accounts (in `backend/data/roadsos.db`):**  
> - Coordinator (`admin`): `admin@roadsos.com` / `Password@123`  
> - Hospital (`facility`, AIIMS Bhubaneswar Trauma Center): `hospital@roadsos.com` / `Password@123`
