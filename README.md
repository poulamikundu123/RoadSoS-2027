# RoadSoS

Offline-first pre-hospital emergency response web app built for **Road Safety Hackathon 2027** (CoERS & RBG Labs, IIT Madras x PanIIT Odisha Summit 2027), targeting **Theme 03: Emergency Care that Saves Crash Victims**.

RoadSoS helps crash victims, bystanders, hospitals, and district coordinators bridge the Golden-Hour gap on low-connectivity Indian roads — with zero mandatory paid API keys, zero login wall during an emergency, single-file SQLite storage, and honest disclosure of every measured limit.

> **Submission Links (Team Esencia · Theme 03)**
> - **Idea Submission (PDF):** https://drive.google.com/file/d/10o1L79i2VOcBymMmBBquc-LsU6DtTTsi/view?usp=sharing
> - **Pitch Deck (9 slides, PDF):** https://drive.google.com/file/d/1eMiJfL69t3A5i4hqVS3YEu7oy3fVehLN/view?usp=sharing
> - **Demo Video (≤2 min):** https://drive.google.com/file/d/1kx673VZ_pRI20tp18m9QQDiSXkZdNmtM/view?usp=drive_link
> - **GitHub Repository:** https://github.com/poulamikundu123/RoadSoS-2027

---

## Table of Contents

1. [Theme and Problem](#1-theme-and-problem)
2. [Solution Overview](#2-solution-overview)
3. [How It Works](#3-how-it-works)
4. [Setup and Run Guide](#4-setup-and-run-guide)
5. [Data Sources, Stack, and Cost](#5-data-sources-stack-and-cost)
6. [Verification, Evaluation Results, and Honest Limits](#6-verification-evaluation-results-and-honest-limits)
7. [Demo Video and Pitch Deck Links](#7-demo-video-and-pitch-deck-links)
8. [Team](#8-team)
9. [API Reference and Repository Layout](#9-api-reference-and-repository-layout)
10. [Future Scope](#10-future-scope)
11. [Credits and References](#11-credits-and-references)

---

## 1. Theme and Problem

**Theme 03 — Emergency Care that Saves Crash Victims**

As documented in the Road Safety Hackathon 2027 problem brief, India recorded **36.3 deaths per 100 road accidents in 2024**, up from **21.6 in 2005**. On rural highways and semi-urban stretches, three pre-hospital breakdowns turn survivable crashes into fatalities:

1. **Connectivity dead zones:** Heavy emergency web apps fail on weak 2G/edge signal or zero mobile data, preventing bystanders from sending structured location and injury details.
2. **Wrong first hospital (secondary-transfer delay):** Naive "nearest pin" navigation frequently routes unconscious or heavily bleeding patients to small primary clinics that lack a 24/7 emergency room, CT scan, or blood bank — wasting critical minutes on inter-hospital transfers.
3. **Bystander panic and unsafe actions:** Without calm, immediate, offline instructions, well-meaning bystanders make dangerous mistakes (moving suspected spine injuries, removing two-wheeler helmets, pouring oil on burns, or crowding fire/fuel hazards).

RoadSoS focuses strictly on the **pre-hospital Golden-Hour window** — complementary to existing national post-crash data systems (such as iRAD/eDAR) and blackspot analytics platforms (such as Sanjaya), not a replacement for them.

---

## 2. Solution Overview

RoadSoS is a **Progressive Web App (PWA)** backed by a **FastAPI + single-file SQLite** server that runs locally at zero cost with no mandatory external API keys or `.env` file.

### Key Capabilities

- **Zero-login emergency SOS:** Victims and bystanders can trigger an SOS alert, view offline first-aid steps, and search capable hospitals immediately with no sign-up and no CAPTCHA barrier.
- **Single-SMS GSM-7 emergency packet (`RS27;...`):** Compresses GPS link, severity, vehicle type, injury flags, victim count, blood group, allergy, and timestamp into one standard SMS under 160 septets so alerts travel over regular 2G cellular signal via the native `sms:` app.
- **Offline first-aid guidance:** Deterministic ABC/START triage engine with 11 structured protocol cards, explicit "DO NOT" warnings, severity escalation, and optional browser read-aloud (`speechSynthesis`).
- **Global, auto-on crash impact detection (riders and guests):** Active by default across every rider page (not only the Home screen) on supporting HTTPS mobile browsers, and automatically paused/hidden for Hospital and Coordinator accounts. Monitors for a high-g hit followed by stillness or tilt, with a 15-second cancel countdown (plus device vibration on supported phones), honest per-device states (`Watching live`, `Tap to allow` on iOS, `No phone sensor` on desktop), and a calm 1-hour reminder whenever paused.
- **Capability-matched hospital routing:** Skips facilities marked **Full / paused** and, for serious crashes, skips clinics missing required trauma tier, 24/7 ER, CT scan, or blood bank — recommending the closest open hospital equipped for the reported injuries.
- **Three-role access control with separate views and progressive privacy:** **Rider / Guest**, **Hospital / Blood Bank**, and **District Coordinator** each get a dedicated workspace, navigation menu, and mobile bottom bar. **Test results** (`/benchmarks`) is restricted to **Coordinator** accounts in the UI, and hospitals see only an anonymized triage summary and approximate coordinates until they explicitly accept a case, which atomically locks the case and reveals identity, phone, allergies, and exact coordinates.
- **Plain-English interface:** Every page avoids raw database enums and technical jargon so stressed riders, bystanders, and hospital staff can scan actions quickly.
- **Direct India emergency dialing:** Quick-dial links for **112** (Emergency), **108** (Ambulance), **1033** (Highway), **100** (Police), and **101** (Fire) appear across primary flows.

### Screenshots

| Emergency Home (`/`) | Capability-Matched Hospital Map (`/map`) |
| :---: | :---: |
| ![Emergency Home](docs/screenshots/home.png) | ![Hospital Map](docs/screenshots/map.jpg) |
| Zero-login SOS, emergency text preview, honest sensor status & quick first-aid cards | Skips under-equipped nearest clinic (*Araidanga Hospital*) → *SDH, Rajmahal* (`+14.4 min`) |

| Offline First Aid (`/triage`) | Hospital Inbox (`/facility`) |
| :---: | :---: |
| ![Offline First Aid](docs/screenshots/triage.png) | ![Hospital Inbox](docs/screenshots/facility.png) |
| Deterministic ABC/START cards with `DO NOT` warnings & read-aloud | AIIMS Bhubaneswar Trauma Center desk: live Open/Full toggle, radius & SMS decoder |

| District Coordinator Overview (`/admin`) | Test Results & Known Limits (`/benchmarks`) |
| :---: | :---: |
| ![Coordinator Overview](docs/screenshots/admin.png) | ![Test Results](docs/screenshots/benchmarks.png) |
| District KPIs across 370 facilities, alerts & audit log | Honest synthetic crash evaluation disclosing false positives |

### Scope Discipline (Intentionally Left Out)

- No PostgreSQL dependency (single-file SQLite avoids setup blockers on reviewer machines).
- No mandatory Google Maps API key, Twilio account, or cloud LLM key.
- No fake live ICU bed counters, fake ER crowd scores, or fabricated crash telemetry.
- No non-emergency POI categories (mechanics, puncture shops, showrooms, petrol pumps).
- No CAPTCHA on emergency SOS (replaced by server-side sliding-window rate limits, 120s duplicate deduplication, and 60s cooldown).

---

## 3. How It Works

### 3.1 System Architecture

```text
+-------------------------------------------------------------------+
|               Browser / PWA  (React 19 + Vite 6)                  |
|  - Guest SOS & Medical Card (localStorage)                        |
|  - Offline first-aid cache (Service Worker + IndexedDB SOS queue) |
|  - Leaflet / OpenStreetMap map with offline fallback grid         |
|  - Client-side GSM-7 SMS encoder & crash replay / sensor monitor  |
+------------------------------+------------------------------------+
                               | REST JSON (Bearer token / HttpOnly cookie)
                               v
+-------------------------------------------------------------------+
|            FastAPI Backend  (backend/main.py, Python 3.11+)       |
|  - Auth & RBAC (PBKDF2-SHA256 200k + signed tokens)               |
|  - Routers: public, auth, citizen, facility, admin                |
|  - Services: sms_codec, triage, routing, crash_detector, abuse    |
|  - Optional hooks (disabled by default): OSRM, Twilio             |
+------------------------------+------------------------------------+
                               | SQLAlchemy 2.0 (WAL + foreign_keys=ON)
                               v
+-------------------------------------------------------------------+
|          Single-File SQLite Database (backend/data/roadsos.db)    |
|  facilities | users | citizen_profiles | incidents                |
|  incident_events | audit_logs | route_cache                       |
+-------------------------------------------------------------------+
```

### 3.2 Three-Role Access Model and Dedicated Views

| Role | Account Creation | Default `/` & Visible Menu | Crash Sensor / SOS | Responsibilities and Permissions |
| --- | --- | --- | --- | --- |
| **Rider / Bystander** (`citizen` or guest) | Zero login needed for SOS, map, first aid, and local medical card. Optional sign-up to back up medical card across devices. | Default: Emergency Home. Menu: **Emergency**, **Hospitals**, **First aid**, **Medical card** (+ Sign in / Add hospital). | **ON** (auto crash sensor + 1-hr reminder + SOS modal) | Send SOS (online or queued offline), open pre-filled SMS via native dialer, follow offline first-aid steps, save blood group / allergies / up to 5 emergency contacts, review past alerts (when signed in). |
| **Hospital / Blood Bank** (`facility`) | Self-registers via `/register-facility`. Starts as `pending` and cannot view alerts until approved by a coordinator. | Redirects `/` to **Hospital inbox** (`/facility`). Menu: **Hospital inbox**, **Hospitals** (read-only map), **Sign out**. | **OFF** (sensor, reminders, and SOS buttons hidden) | Manage live status (**Taking cases** / **Full / paused**), service radius (5-50 km), and capability flags (24/7 ER, CT scan, blood bank). Care-level upgrades enter `reverify` while the previously approved tier stays active. View anonymized alerts in radius, accept atomically (`200` winner / `409` if already claimed), unlock full patient info and pre-arrival checklist, advance status (`accepted` -> `bay_ready` -> `arrived`), decode pasted 2G SMS packets, and download eDAR-aligned JSON handoff reports. |
| **District Coordinator** (`admin`) | Seeded via CLI (`backend/seed.py --bootstrap-admin`) only — no public admin signup endpoint exists. | Redirects `/` to **District overview** (`/admin`). Menu: **Overview**, **Hospitals** (read-only map), **Test results** (`/benchmarks`), **Sign out**. | **OFF** (sensor, reminders, and SOS buttons hidden) | View district overview KPIs (open alerts, pending reviews, open/full hospitals, typical accept time, wrong-hospital trips avoided), inspect offline evaluation results and known limits, approve/reject/pause hospitals, add verified hospitals, manually log/assign/reassign/close alerts, inspect the audit log, and download a district-wide JSON handoff bundle. |

Staff accounts (`facility` and `admin`) visiting rider-only routes (`/`, `/triage`, `/ice`) are automatically redirected to their own workspace, and `/benchmarks` (**Test results**) is gated behind `role='admin'` in the frontend router.

### 3.3 Single-SMS GSM-7 Codec (`RS27;...`)

Standard SMS holds **160 GSM-7 septets**. Note that the pipe character `|` consumes **2 septets** in the GSM 03.38 extension table, so RoadSoS uses semicolons (`;`) as field delimiters to guarantee 1-septet encoding.

Reference vector (verified identically in both Python [`backend/services/sms_codec.py`](backend/services/sms_codec.py) and JavaScript [`frontend/src/lib/smsCodec.js`](frontend/src/lib/smsCodec.js)):

```text
SOS! https://maps.google.com/?q=20.2961,85.8245 RS27;CR;2W;UNC,BLD;N2;BG:O+;A:PCN;1766146000
```

- Length: **92 / 160 septets** (fits in 1 standard SMS with room to spare).
- Field order: `RS27`, severity (`CR`/`MD`/`MN`), vehicle (`2W`/`4W`/`HV`/`PED`/`OTH`), injury flags (`UNC`, `NBR`, `BLD`, `SPN`, `BRN`, `FRC`, `TRP`, `FIR`, `CHD`), victim count (`N<count>`), blood group (`BG:<group>`), sanitized allergy (`A:<text>`), optional landmark, and Unix timestamp.
- Non-GSM-7 characters (emojis, regional scripts, braces, pipes) are safely stripped/sanitized. Low-priority text (landmark, then allergy) is trimmed automatically if a message approaches 160 septets. Malformed strings fail safely without crashing hospital intake.

### 3.4 Capability-Matched Routing Logic

Instead of sorting solely by straight-line distance, [`backend/services/routing.py`](backend/services/routing.py) checks four verifiable static attributes plus one live facility-managed status flag:

- `trauma_tier` (`level_1`, `level_2`, `level_3`, `district_hq`, `chc`, `phc`)
- `has_24x7_er`
- `has_ct_scan`
- `has_blood_bank`
- `is_accepting` (**Taking cases** / **Full / paused**)

Priority rules:
- **Minor cases:** Nearest accepting facility with a 24/7 ER (avoids crowding major trauma centers).
- **Critical / Serious cases:** Prioritizes accepting facilities that meet all required capabilities (`trauma_tier` in `level_1` / `level_2` / `level_3` / `district_hq` for critical, `has_ct_scan` for `UNC`/`NBR`/`SPN`, `has_blood_bank` for `BLD`), then minimizes missing core capabilities and ETA.
- **Distance & ETA estimation:** Uses Haversine distance multiplied by a `1.30` road-winding factor and a blended `45 km/h` base speed with explicit heuristic light/weather multipliers (`clear_day: 1.00`, `night: 0.80`, `rain: 0.70`, `night_rain: 0.60`). These are conservative planning estimates, not live traffic. Optional live OSRM road polylines can be enabled with `ENABLE_OSRM=1`.

### 3.5 Offline First-Aid Triage and Crash Detection

- **Deterministic triage ([`backend/services/triage.py`](backend/services/triage.py)):** Maps observed signs (`FIR`, `NBR`, `UNC`, `BLD`, `SPN`, `TRP`, `CHD`, `BRN`, `FRC`), vehicle type, and injured count to ordered first-aid cards and hospital pre-arrival checklists (`BAY`, `DECON`, `AIRWAY`, `BLOOD`, `SPINE`, `CRUSH`, `PEDS`, `BURN`, `ORTHO`, `SURGE`, `STD`). Conservative escalation ensures the server never downgrades severity when critical flags are present.
- **Two-stage crash detector ([`backend/services/crash_detector.py`](backend/services/crash_detector.py), [`frontend/src/AppContext.jsx`](frontend/src/AppContext.jsx)):** Shared JSON thresholds (`backend/data/crash_detector_config.json`) check for an impact peak (4.2g threshold) followed by post-impact stillness or sustained tilt. The browser listener runs globally across all **rider and guest** routes inside `AppContext` (automatically paused when signed in as `facility` or `admin` so staff desks never receive crash alerts or reminder bars), starts automatically on Android HTTPS browsers, prompts with a single tap on iOS Safari (required by Apple), waits for a real sensor reading before showing `Watching live`, and saves the pause toggle in `localStorage`. Any triggered hit opens a global **15-second cancel dialog** (`CrashCountdownDialog.jsx`) with optional vibration (`navigator.vibrate`). If paused for 1 hour or longer on a rider session, a gentle reminder bar appears with **Turn back on** and **Remind in 1 hr** (plus a standard browser notification if notification permission is already granted).

### 3.6 Security and Abuse Safeguards

- Password hashing uses Python stdlib `hashlib.pbkdf2_hmac` (SHA-256, 200,000 iterations, random per-user salt).
- Session tokens are HMAC-signed via `itsdangerous` and accepted via Bearer header or `HttpOnly` cookie.
- Atomic SQL conditional `UPDATE` prevents two hospitals from accepting the same crash alert simultaneously (`200` for winner, `409 Conflict` for others).
- Every admin approval/rejection/revocation, incident assignment, and hospital capability change writes an audit record (`audit_logs`).
- Public SOS uses in-memory sliding-window rate limiting, hashed guest client keys, 120-second duplicate deduplication, and 60-second cooldown — never a CAPTCHA.
- Security response headers are attached by middleware in `backend/main.py`.
- All rendered HTML inside Leaflet popups escapes untrusted strings.

---

## 4. Setup and Run Guide

### Prerequisites

- **Windows** (for the included `.bat` scripts) — manual cross-platform commands for macOS/Linux are also listed below.
- **Python 3.11+** (verified on Python 3.14.4)
- **Node.js 18+** and **npm**

No `.env` file, PostgreSQL server, Docker container, or API key is required for local use.

### 4.1 One-Click Setup (Windows)

From the repository root, run:

```bat
setup.bat
```

`setup.bat` performs six automated steps:
1. Creates (or reuses) `.venv` using Python.
2. Installs backend dependencies from `backend\requirements.txt`.
3. Initializes `backend\data\roadsos.db`, **auto-loads all 370 curated hospitals and emergency facilities** from `backend\data\facilities_seed.json` (idempotent — safe to re-run without duplicates), and **auto-bootstraps optional `ADMIN_*` / `FACILITY_*` accounts** if a local `backend\.env` exists.
4. Runs `scripts\run_evals.py` to refresh `backend\data\eval_results.json` (served at `GET /api/benchmarks` and displayed on the Coordinator-only **Test results** page).
5. Installs frontend packages inside `frontend\`.
6. Builds the production frontend bundle (`frontend\dist`).

Useful flags:
- `setup.bat --reset-db` — wipes and recreates `backend\data\roadsos.db` from scratch before reloading the 370 curated facilities and refreshing eval results.
- `setup.bat --no-pause` — skips the final `pause` prompt (useful for scripted runs).

### 4.2 Starting and Stopping the App (Windows)

Launch both servers, verify health checks, and open the browser automatically:

```bat
start.bat
```

- Frontend (Vite dev server with `/api` proxy): `http://127.0.0.1:5173`
- Backend API: `http://127.0.0.1:8000`
- Interactive Swagger docs: `http://127.0.0.1:8000/docs`
- Health endpoint: `http://127.0.0.1:8000/api/health`

Flags: `start.bat --no-browser`, `start.bat --no-pause`.

Stop both servers and close their terminal windows cleanly:

```bat
stop.bat
```

### 4.3 Manual Setup (macOS / Linux / Custom Shell)

```bash
# 1. Python virtual environment and backend packages
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt

# 2. Initialize SQLite database and load the 370 curated facilities
python -m backend.seed --facilities backend/data/facilities_seed.json

# 3. Generate offline evaluation results
python scripts/run_evals.py

# 4. Install and build frontend
npm --prefix frontend install
npm --prefix frontend run build

# 5a. Run backend API (terminal 1)
uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload

# 5b. Run frontend dev server (terminal 2)
npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Single-server mode (production-style local preview): after `npm --prefix frontend run build`, running `uvicorn backend.main:app --host 127.0.0.1 --port 8000` serves both the `/api/*` endpoints and the built SPA from `frontend/dist`.

### 4.4 Coordinator (Admin) and Hospital Demo Accounts

The bundled SQLite database (`backend/data/roadsos.db`) already ships with all **370 curated facilities** and two generic demo logins so reviewers can test all three roles immediately:

- **Coordinator (`admin`):** `admin@roadsos.com` / `Password@123`
- **Hospital (`facility`, linked to AIIMS Bhubaneswar Trauma Center):** `hospital@roadsos.com` / `Password@123`

`setup.bat` also checks if a local `backend/.env` exists and automatically runs `--bootstrap-admin` and/or `--bootstrap-facility` whenever those variables are set (skipping cleanly when `backend/.env` is absent). To create custom accounts manually via environment variables:

Windows PowerShell:

```powershell
$env:ADMIN_EMAIL = "admin@example.com"
$env:ADMIN_PASSWORD = "ChooseAStrongPassword123"
$env:ADMIN_NAME = "District Coordinator"
.\.venv\Scripts\python.exe -m backend.seed --bootstrap-admin

# Optional: also link a verified hospital login to an existing facility row
$env:FACILITY_EMAIL = "er@example.com"
$env:FACILITY_PASSWORD = "ChooseAStrongPassword123"
$env:FACILITY_NAME = "AIIMS Bhubaneswar Trauma Center"
$env:FACILITY_CONTACT_NAME = "AIIMS ER Desk"
.\.venv\Scripts\python.exe -m backend.seed --bootstrap-facility
```

macOS / Linux:

```bash
ADMIN_EMAIL="admin@example.com" \
ADMIN_PASSWORD="ChooseAStrongPassword123" \
ADMIN_NAME="District Coordinator" \
python -m backend.seed --bootstrap-admin
```

You can then sign in at `/login` to access `/admin` or `/facility`, or register a brand-new hospital at `/register-facility` and approve it from `/admin` to test the full verification workflow end to end.

### 4.5 Optional Environment Variables

Copy `backend/.env.example` to `backend/.env` only if you want to customize behavior:

| Variable | Default | Purpose |
| --- | --- | --- |
| `APP_ENV` | `development` | Set to `production` to enforce mandatory `SECRET_KEY` and disable `/api/auth/demo-accounts`. |
| `SECRET_KEY` | ephemeral dev key | Required strong random string in production. |
| `ENABLE_OSRM` | `0` | Set to `1` to fetch live road polylines from `OSRM_BASE_URL` when online (cached in `route_cache`). |
| `DATABASE_URL` | `sqlite:///backend/data/roadsos.db` | Override SQLite database path. |
| `TWILIO_SID` / `TWILIO_TOKEN` / `TWILIO_PHONE` | unset | Optional server-side SMS fan-out (inactive unless all three are configured). |
| `SOS_DUPLICATE_WINDOW_SECONDS` | `120` | Deduplication window for repeat SOS submissions. |
| `SOS_COOLDOWN_SECONDS` | `60` | Minimum cooldown between distinct SOS alerts per client. |
| `SESSION_COOKIE_SECURE` | `0` | Set to `1` when deploying behind HTTPS. |

### 4.6 Running Automated Tests and Evaluations

```powershell
# Backend test suite (uses isolated temporary SQLite databases)
.\.venv\Scripts\python.exe -m pytest backend\tests -v

# Refresh offline evaluation report (backend/data/eval_results.json)
.\.venv\Scripts\python.exe scripts\run_evals.py

# Frontend production build check
npm --prefix frontend run build
```

### 4.7 Mobile Device Testing (HTTPS Tunnel)

Mobile browsers require **HTTPS** for GPS (`Use my location`), `DeviceMotion` crash sensors, and offline Service Worker caching. The simplest setup exposes the single FastAPI server (which serves both `/api/*` and `frontend/dist`) on port `8000` — avoiding Vite's `allowedHosts` block and CORS setup:

1. Run `setup.bat` once so `frontend/dist` exists.
2. Start the server (Terminal 1):
   ```bat
   .\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
   ```
3. Expose port `8000` over HTTPS (Terminal 2):
   ```bat
   cloudflared tunnel --url http://127.0.0.1:8000
   ```
   *(Free, no signup required; `ngrok http 8000` also works.)*
4. Open the printed `https://...trycloudflare.com` URL on Android Chrome or iOS Safari. Press `Ctrl + C` in both terminals when finished testing.

---

## 5. Data Sources, Stack, and Cost

### 5.1 Tech Stack and Running Cost

| Layer | Technology | Cost |
| --- | --- | --- |
| Backend | Python 3.11+, FastAPI, Uvicorn, SQLAlchemy 2.0, Pydantic v2 | Free / open source |
| Database | SQLite (single file, WAL mode) | Free / zero infra |
| Auth | stdlib `pbkdf2_hmac` SHA-256 + `itsdangerous` | Free / built in |
| Frontend | React 19, Vite 6, React Router 6, PWA Service Worker | Free / open source |
| Maps & Icons | Leaflet + OpenStreetMap tiles, Phosphor Icons | Free (public attribution) |
| Fonts | Archivo, IBM Plex Sans, Geist Mono | Free |
| SMS Delivery | Native device `sms:` URI (user's regular cellular plan) | Free for platform |
| **Total API / Hosting Cost** | **Zero mandatory paid keys or servers** | **INR 0** |

### 5.2 Curated Real-World Facility Dataset (`backend/data/facilities_seed.json`)

The bundled seed file contains **370 unique real-world facilities** across three 40 km test corridors, curated via [`scripts/curate_osm_facilities.py`](scripts/curate_osm_facilities.py) from OpenStreetMap Overpass API data combined with publicly verifiable government hospital designations. Non-emergency/irrelevant types (eye, dental, skin, vet, cancer-only, AYUSH, maternity-only) were excluded, and unknown CT/blood/trauma capabilities were deliberately left `false`/`none` rather than guessed.

**By Corridor (40 km Haversine radius each):**
- **Odisha NH-16** (center `20.30, 85.75`): **235** facilities
- **Siliguri** (center `26.7271, 88.3953`): **87** facilities
- **Malda** (center `25.0108, 88.1411`): **48** facilities

**By Data Source:**
- `osm_public`: **363** (OpenStreetMap contributors — no guessed CT, blood bank, or trauma tiers)
- `govt_public_list`: **7** publicly designated government referral hospitals:
  1. AIIMS Bhubaneswar Trauma Center (`level_1`)
  2. SCB Medical College & Hospital, Cuttack (`level_1`)
  3. Capital Hospital, Bhubaneswar (`level_2`)
  4. Khordha District Headquarters Hospital (DHH) (`district_hq`)
  5. Malda Medical College & Hospital (MMCH) (`level_2`)
  6. North Bengal Medical College & Hospital (NBMCH) (`level_2`)
  7. Siliguri District Hospital (`district_hq`)

**By Type:** `hospital`: 286, `police`: 53, `chc`: 13, `fire`: 11, `trauma_center`: 4, `blood_bank`: 2, `phc`: 1.

**By Trauma Tier:** `level_1`: 2, `level_2`: 3, `district_hq`: 4, `chc`: 13, `phc`: 1, `none`: 347.

> Note: `osm_public` records are **not** guaranteed to be complete or up to date on 24/7 ER, CT scan, or blood bank availability. Post-pilot onboarding is designed to pull authoritative designations from ABDM Health Facility Registry (HFR), NIHFW National Hospital Directory (`data.gov.in`), and `e-RaktKosh`, then keep status current through verified hospital accounts.

---

## 6. Verification, Evaluation Results, and Honest Limits

All numbers below come directly from [`backend/data/eval_results.json`](backend/data/eval_results.json), reproducible anytime via `python scripts/run_evals.py`.

### 6.1 Offline Evaluation Summary

| Module | Metric | Measured Result |
| --- | --- | --- |
| **GSM-7 SMS Codec** | Single-SMS fit (`<=160` septets) | **60 / 60 (100%)**, max observed **154 / 160 septets** |
| | Encode-decode roundtrip accuracy | **60 / 60 (100%)** |
| | Malformed input safely rejected | **4 / 4** |
| **First-Aid Triage** | Safety / severity test cases (`en`, `hi`, `or`) | **36 / 36 (100%)**, critical recall **100%**, DO-NOT coverage **100%** |
| **Crash Detector** (140 synthetic traces, v1.0.0) | Recall (real crashes caught) | **100% (40 / 40)** |
| | Precision (alerts that were real crashes) | **60.61% (40 / 66)** — **26 false alarms** |
| | F1 Score | **75.47%** |
| **Capability Routing** (370 facilities, 30 sample rural points) | Cases redirected to better-equipped hospital | **19 / 30 (63.33%)**, avg extra ETA **+15.53 min** |

### 6.2 Crash Sensor Breakdown by Synthetic Scenario

> **Important disclosure:** These metrics were measured on **computer-modeled synthetic accelerometer waveforms**, NOT physical vehicle crash tests. `phone_drop` and `gravel_vibration` were included intentionally to expose false-positive risk honestly.

| Scenario | Expected Alert | Triggered | Rate |
| --- | --- | --- | --- |
| Bike crash (`impact_2w`) | Yes | 20 / 20 | 100% |
| Car rollover (`rollover_4w`) | Yes | 20 / 20 | 100% |
| Speed bump (`speed_breaker`) | No | 0 / 20 | 0% |
| Hard brake (`hard_brake`) | No | 0 / 20 | 0% |
| Big pothole (`pothole_rural`) | No | 1 / 20 | 5% |
| Rough gravel road (`gravel_vibration`) | No | 5 / 20 | 25% |
| Dropped phone (`phone_drop`) | No | 20 / 20 | 100% (known false positive) |

### 6.3 Hospital Routing Breakdown by Corridor

Sample critical cases (unconscious + heavy bleeding) placed near smaller rural facilities using heuristic road-factor ETA (not live traffic):

| Corridor | Sample Points | Redirected to Better Hospital | Rate | Avg Extra Drive Time |
| --- | --- | --- | --- | --- |
| Odisha NH-16 (40 km) | 10 | 5 / 10 | 50% | +4.58 min |
| Malda (40 km) | 10 | 6 / 10 | 60% | +14.62 min |
| Siliguri (40 km) | 10 | 8 / 10 | 80% | +23.05 min |
| **Combined (370 facilities)** | **30** | **19 / 30** | **63.33%** | **+15.53 min** |

### 6.4 Automated Test Checks

- Backend pytest suite (`backend/tests/`): **14 / 14 passed** (covering RBAC isolation, atomic accept `200`/`409`, reverify tier safety, GSM-7 codec limits, incident deduplication/cooldown, and capability routing).
- Frontend production build (`npm --prefix frontend run build`): passes cleanly with Vite 6 (`dist/assets/index-*.js`).
- Note: The `eDAR` / handoff JSON export is **eDAR-aligned in structure** for portability — it is **not** connected to an official NIC/MoRTH production API.

### 6.5 Known Real-World Limits and Mitigations

| Situation | Limitation | Current Mitigation |
| --- | --- | --- |
| **Night or dark roads** | Hard to judge bleeding or landmarks; screen glare hampers reading. | High-contrast cards, auto-embedded map pin, conservative `0.80x` night ETA speed factor. |
| **Rain or wet screen** | Missed taps, dampened sensor readings in pouches, slower travel. | Large touch targets, optional read-aloud, conservative `0.70x` rain ETA speed factor. |
| **Rough / unpaved roads** | Sustained vibration raises false-positive risk (`25%` on synthetic gravel traces). | Post-impact stillness/tilt check, 15-second cancel countdown, disclosed FP rate. |
| **Zero 2G / 4G coverage** | Neither HTTP alerts nor `sms:` leave the device in dead zones. | Offline first-aid steps work immediately; alert queues in IndexedDB until signal returns. |
| **Dropped phone** | Hard drop creates spike + sudden stillness mimicking a crash (`100%` FP in test traces). | Loud/clear 15-second cancel modal prevents accidental dispatch; documented openly. |
| **Locked phone / background tab** | Mobile browsers suspend motion sensors when locked or in battery saver mode. | Disclosed on the UI; native Android/iOS companion app is planned next. |
| **iOS Safari motion permission** | Apple blocks websites from auto-starting `DeviceMotion` without a user tap. | App shows a clear 1-tap `Allow sensor` prompt on iPhone instead of pretending detection is active. |
| **Closed-app hourly reminders** | Browsers stop local timers when the tab or app is closed; true background reminders need Web Push or a native app. | 1-hour reminder triggers reliably while the app is open or when reopened (plus browser notification if already granted); OS-level reminders planned in the native app. |
| **Outdated hospital status** | If an ER forgets to mark itself **Full / paused**, routing can pick a saturated hospital. | `status_updated_at` timestamps, coordinator override, planned HFR registry sync. |
| **Offline read-aloud voices** | Browser `speechSynthesis` may lack regional voices offline depending on OS. | Written cards always work offline; UI warns gracefully if speech is unavailable. |
| **Frontend language** | Currently ships English-only in the UI while backend `triage_protocols.json` holds `en`, `hi`, and `or`. | Language switcher deferred cleanly until UI translations are reviewed. |

---

## 7. Demo Video and Pitch Deck Links

| Deliverable | Format | Link |
| --- | --- | --- |
| **Idea Submission** | PDF (Card 01, all 8 points) | https://drive.google.com/file/d/10o1L79i2VOcBymMmBBquc-LsU6DtTTsi/view?usp=sharing |
| **Pitch Deck (9 slides)** | PDF (≤50 MB) | https://drive.google.com/file/d/1eMiJfL69t3A5i4hqVS3YEu7oy3fVehLN/view?usp=sharing |
| **Demo Video (≤2 min)** | Google Drive (Viewer access) | https://drive.google.com/file/d/1kx673VZ_pRI20tp18m9QQDiSXkZdNmtM/view?usp=drive_link |
| **Source Code Repository** | GitHub | https://github.com/poulamikundu123/RoadSoS-2027 |

---

## 8. Team

| Member | Role | Primary Responsibilities |
| --- | --- | --- |
| **Raj Khan** | Backend | FastAPI architecture, SQLite schema and WAL setup, 3-role RBAC authentication, atomic accept flow, GSM-7 SMS codec, deterministic triage engine, capability-matched routing, crash detector service, facility data curation, evaluation suite, and pytest coverage. |
| **Poulami Kundu** | Frontend | React 19 + Vite PWA interface, responsive mobile-first layouts, emergency SOS flow and medical card, offline first-aid UI, interactive Leaflet hospital map, crash detector replay monitor, hospital inbox and coordinator dashboards, accessibility, and plain-English UX copy. |

---

## 9. API Reference and Repository Layout

Full REST contract details are maintained in [`backend/API_CONTRACT.md`](backend/API_CONTRACT.md).

### Endpoint Summary

- **Public / Guest-first (`/api`):** `GET /health`, `GET /facilities/nearby`, `POST /routing/recommend`, `POST /sms/encode`, `POST /sms/decode`, `POST /incidents`, `GET /triage/protocols`, `POST /triage/evaluate`, `GET /crash/config`, `GET /crash/replay-traces`, `GET /benchmarks` *(JSON endpoint stays public for offline eval caching; the `/benchmarks` UI page is gated to Coordinator/`admin` accounts only)*.
- **Auth (`/api/auth`):** `POST /register-citizen`, `POST /register-facility`, `POST /login`, `POST /logout`, `GET /me`, `GET /demo-accounts` (dev only).
- **Citizen (`/api/citizen`):** `GET /profile`, `PUT /profile`, `GET /incidents`.
- **Hospital (`/api/facility`):** `GET /me`, `PATCH /me`, `GET /alerts`, `GET /alerts/{id}`, `POST /alerts/{id}/accept`, `POST /alerts/{id}/status`, `POST /sms-intake`, `GET /alerts/{id}/edar-export`.
- **Coordinator (`/api/admin`):** `GET /overview`, `GET /facilities`, `POST /facilities`, `PATCH /facilities/{id}`, `POST /facilities/{id}/decision`, `POST /incidents`, `POST /incidents/{id}/assign`, `POST /incidents/{id}/close`, `GET /audit-logs`, `GET /edar-bundle`.

### Repository Layout

```text
RoadSoS-2027/
  README.md                          # Complete documentation (this file)
  setup.bat                          # One-click Windows setup (370 hospitals + evals + optional .env accounts)
  start.bat                          # Starts backend (8000) + frontend (5173) and opens app
  stop.bat                           # Stops both servers and closes terminals cleanly
  docs/
    screenshots/                     # App screenshots embedded in README.md (home, map, triage, facility, admin, benchmarks)
  backend/
    main.py                          # FastAPI entry point, middleware, optional SPA mount
    config.py                        # __file__-anchored paths and env settings
    db.py                            # SQLite WAL engine and session setup
    models.py                        # 7 SQLAlchemy tables with constraints
    auth.py                          # PBKDF2 hashing, signed tokens, role guards
    schemas.py                       # Pydantic v2 request/response schemas
    seed.py                          # Schema init, --facilities, --bootstrap-admin, --bootstrap-facility
    requirements.txt                 # Minimal Python dependencies
    .env.example                     # Optional configuration template
    API_CONTRACT.md                  # Detailed REST API contract
    routers/                         # public, auth, citizen, facility, admin
    services/                        # sms_codec, triage, routing, crash_detector, abuse,
                                     # optional_twilio, serializers
    data/
      facilities_seed.json           # 370 curated OSM + govt referral facilities
      triage_protocols.json          # 11 first-aid cards (EN/HI/OR)
      crash_detector_config.json     # Shared crash detection thresholds
      eval_results.json              # Offline evaluation output served by /api/benchmarks
      roadsos.db                     # Local SQLite database (auto-loaded by setup.bat)
    tests/                           # pytest suite (auth/RBAC, codec, incidents, routing)
  frontend/
    index.html                       # App shell metadata and fonts
    vite.config.js                   # Vite config with /api proxy to port 8000
    package.json                     # Frontend dependencies and scripts
    public/                          # manifest.json, service-worker.js, icon.svg
    src/
      App.jsx, AppContext.jsx        # Role-based routing, RiderOnlyRoute/RoleGate, global crash sensor, offline sync, SOS state
      pages/                         # Home, MapPage, TriagePage, IceCardPage, BenchmarksPage,
                                     # LoginPage, RegisterFacilityPage, FacilityDesk, AdminConsole
      components/                    # Navbar, DispatchStrip, CrashMonitor, CrashCountdownDialog,
                                     # CapabilityMap, PacketCard, SOSModal, Reveal
      lib/                           # api.js, smsCodec.js, crashDetector.js, i18n.js, labels.js
      styles/                        # design-tokens.css, app.css
  scripts/
    curate_osm_facilities.py         # Rebuilds facilities_seed.json from cached Overpass dump + govt overrides
    run_evals.py                     # Runs offline checks and writes eval_results.json
```

---

## 10. Future Scope

1. **Native mobile companion app (Android / iOS):** Ship a dedicated mobile app that solves the core browser limits of a PWA — persistent background and locked-screen crash detection (foreground service on Android / CoreMotion on iOS), reliable OS-level hourly reminder notifications when crash detection is paused even if the app is completely closed, louder emergency sirens that override silent mode during the 15-second cancel countdown, zero iOS Safari per-session permission prompts, direct SMS fallback integration, and optional Bluetooth / smart-helmet sensor pairing.
2. **Real-world sensor validation and model tuning:** Replace synthetic waveforms with anonymized, consented real riding data (rural potholes, speed breakers, unpaved gravel, controlled drops) to lower false positives while preserving recall.
3. **Authoritative government registry integration:** Connect hospital verification and capability attributes to the **ABDM Health Facility Registry (HFR)**, **NIHFW National Hospital Directory**, and **e-RaktKosh** blood-stock feeds, plus periodic heartbeat confirmations so stale hospital status expires automatically.
4. **Automated 2G SMS gateway and 112/108 CAD handoff:** Pair the client-side `RS27;...` codec with a registered shortcode/GSM modem receiver so incoming texts auto-populate hospital inboxes without manual copy-paste, and pursue formal pilot API integration with state **108** ambulance dispatch and **NIC/MoRTH eDAR**.
5. **Multilingual UI and offline voice packs:** Enable reviewed Hindi, Odia, Bengali, and additional regional UI translations (backend first-aid cards already include `en`, `hi`, and `or`) paired with compact downloadable voice cues for bystanders with low literacy.
6. **Offline vector map packs:** Bundle downloadable corridor MBTiles/PMTiles so street geometry remains visible with zero cellular signal instead of falling back to the coordinate grid.
7. **Live traffic and ambulance telemetry:** Layer real road speeds and ambulance location sharing on top of the current distance/weather heuristic once connected to state dispatch partners.
8. **Multi-tenant deployment and hardening:** Migrate from single-file SQLite to managed relational storage only when scaling past single-district pilot volume, adding SMS verification for citizen backups, OTP-based hospital onboarding, automated backups, and observability alerts.

---

## 11. Credits and References

### Open Data, Libraries, and References

- **Map and facility data:** OpenStreetMap contributors (via Overpass API), plus publicly listed government hospital designations (AIIMS Bhubaneswar, SCB Cuttack, Capital Hospital Bhubaneswar, Khordha DHH, Malda Medical College & Hospital, North Bengal Medical College & Hospital, Siliguri District Hospital).
- **First-aid guidance references:** Public WHO, ICRC, and Red Cross emergency first-aid principles.
- **Software and design assets:** FastAPI, SQLAlchemy, Pydantic, React, Vite, React Router, Leaflet, Phosphor Icons, Archivo, IBM Plex Sans, and Geist Mono.
