@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "NO_PAUSE=0"
set "RESET_DB=0"
for %%A in (%*) do (
  if /I "%%~A"=="--no-pause" set "NO_PAUSE=1"
  if /I "%%~A"=="--reset-db" set "RESET_DB=1"
)

echo ==============================================================
echo   RoadSoS - Full Project Setup with Curated Data and Evals
echo ==============================================================
echo.

where python >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Python is not installed or not on PATH. Install Python 3.11+ first.
  goto :fail
)

where node >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Node.js is not installed or not on PATH. Install Node.js 18+ first.
  goto :fail
)

where npm >nul 2>&1
if errorlevel 1 (
  echo [ERROR] npm is not installed or not on PATH.
  goto :fail
)

echo [1/6] Checking Python virtual environment...
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
  if errorlevel 1 (
    echo [ERROR] Failed to create Python virtual environment.
    goto :fail
  )
  echo       Created .venv
) else (
  echo       Reusing existing .venv
)

echo [2/6] Installing backend dependencies...
".venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
".venv\Scripts\python.exe" -m pip install -r "backend\requirements.txt"
if errorlevel 1 (
  echo [ERROR] Failed to install backend Python packages.
  goto :fail
)

if "%RESET_DB%"=="1" (
  echo [3/6] Resetting SQLite database and loading curated facilities...
  if exist "backend\data\roadsos.db" del /f /q "backend\data\roadsos.db"
  if exist "backend\data\roadsos.db-wal" del /f /q "backend\data\roadsos.db-wal"
  if exist "backend\data\roadsos.db-shm" del /f /q "backend\data\roadsos.db-shm"
) else (
  echo [3/6] Initializing SQLite database and loading curated facilities...
)

if exist "backend\data\facilities_seed.json" (
  ".venv\Scripts\python.exe" -m backend.seed --facilities "backend\data\facilities_seed.json"
) else (
  echo       [WARN] backend\data\facilities_seed.json not found. Initializing empty schema.
  ".venv\Scripts\python.exe" -m backend.seed
)
if errorlevel 1 (
  echo [ERROR] Failed to initialize database or load curated facilities.
  goto :fail
)

if not exist "backend\.env" (
  echo       No backend\.env found - skipping optional account bootstrap.
  goto :after_env_bootstrap
)
".venv\Scripts\python.exe" -c "import os, subprocess, sys; import backend.config; flags=[]; (os.getenv('ADMIN_EMAIL','').strip() and os.getenv('ADMIN_PASSWORD','')) and flags.append('--bootstrap-admin'); (os.getenv('FACILITY_EMAIL','').strip() and os.getenv('FACILITY_PASSWORD','') and os.getenv('FACILITY_NAME','').strip()) and flags.append('--bootstrap-facility'); sys.exit(subprocess.call([sys.executable, '-m', 'backend.seed', *flags])) if flags else print('       No bootstrap accounts configured in backend/.env; skipping.')"
if errorlevel 1 (
  echo [ERROR] Failed to bootstrap accounts from backend\.env.
  goto :fail
)
:after_env_bootstrap

".venv\Scripts\python.exe" -c "import sqlite3, pathlib; p=pathlib.Path('backend/data/roadsos.db'); con=sqlite3.connect(p); cur=con.cursor(); ts=[r[0] for r in cur.execute(\"SELECT name FROM sqlite_master WHERE type='table'\").fetchall()]; counts={t:cur.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in ts}; con.close(); print('       DB counts:', counts)"
if errorlevel 1 (
  echo [ERROR] Failed to verify SQLite database.
  goto :fail
)

echo [4/6] Running offline evaluation suite and generating test results...
".venv\Scripts\python.exe" "scripts\run_evals.py" >nul
if errorlevel 1 (
  echo [ERROR] Failed to run scripts\run_evals.py.
  goto :fail
)
".venv\Scripts\python.exe" -c "import json, pathlib; d=json.loads(pathlib.Path('backend/data/eval_results.json').read_text(encoding='utf-8')); print('       Evals refreshed:', 'sms=' + str(round(d['sms_codec']['single_sms_rate']*100)) + '%%', 'crash_recall=' + str(round(d['crash_detector']['recall']*100)) + '%%', 'crash_precision=' + str(round(d['crash_detector']['precision']*100)) + '%%', 'triage=' + str(round(d['triage_protocols']['pass_rate']*100)) + '%%', 'routing_avoided=' + str(d['capability_routing'].get('secondary_transfers_avoided', 0)) + '/' + str(d['capability_routing'].get('sample_points', 0)))"
if errorlevel 1 (
  echo [ERROR] Failed to verify backend\data\eval_results.json.
  goto :fail
)

echo [5/6] Installing frontend dependencies...
call npm --prefix "frontend" install
if errorlevel 1 (
  echo [ERROR] Failed to install frontend npm packages.
  goto :fail
)

echo [6/6] Building frontend production bundle...
call npm --prefix "frontend" run build
if errorlevel 1 (
  echo [ERROR] Frontend production build failed.
  goto :fail
)

echo.
echo ==============================================================
echo   Setup complete.
echo   Curated hospitals loaded and offline test results generated.
echo   Run start.bat to launch both servers and open the app.
echo ==============================================================
if "%NO_PAUSE%"=="0" pause
exit /b 0

:fail
echo.
echo Setup failed. Check the error message above.
if "%NO_PAUSE%"=="0" pause
exit /b 1
