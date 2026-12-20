@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "NO_BROWSER=0"
set "NO_PAUSE=0"
for %%A in (%*) do (
  if /I "%%~A"=="--no-browser" set "NO_BROWSER=1"
  if /I "%%~A"=="--no-pause" set "NO_PAUSE=1"
)

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
set "BACKEND_URL=http://127.0.0.1:8000"
set "FRONTEND_URL=http://127.0.0.1:5173"

echo ========================================================
echo   RoadSoS 2027 - Starting Backend + Frontend Servers
echo ========================================================
echo.

if not exist ".venv\Scripts\python.exe" (
  echo [ERROR] .venv not found. Run setup.bat first.
  goto :fail
)
if not exist "frontend\node_modules" (
  echo [ERROR] frontend\node_modules not found. Run setup.bat first.
  goto :fail
)

echo [1/4] Clearing any stale server instances on ports 8000 / 5173...
call "%~dp0stop.bat" --quiet

echo [2/4] Launching Backend API (port 8000) and Frontend Dev (port 5173)...
start "RoadSoS Backend" /D "%ROOT%" cmd /k "title RoadSoS Backend && .venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload"
start "RoadSoS Frontend" /D "%ROOT%" cmd /k "title RoadSoS Frontend && npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173 --strictPort"

echo [3/4] Verifying both servers are ready...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ErrorActionPreference = 'Stop'; " ^
  "$bOk = $false; $fOk = $false; " ^
  "for ($i = 0; $i -lt 45; $i++) { " ^
  "  if (-not $bOk) { try { $r = Invoke-WebRequest -Uri '%BACKEND_URL%/api/health' -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -eq 200) { $bOk = $true; Write-Host '       [OK] Backend ready at %BACKEND_URL%/api/health' } } catch {} } " ^
  "  if (-not $fOk) { try { $r = Invoke-WebRequest -Uri '%FRONTEND_URL%/' -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -eq 200) { $fOk = $true; Write-Host '       [OK] Frontend ready at %FRONTEND_URL%/' } } catch {} } " ^
  "  if ($bOk -and $fOk) { break }; " ^
  "  Start-Sleep -Milliseconds 500 " ^
  "}; " ^
  "if (-not $bOk) { Write-Host '       [FAIL] Backend did not respond on %BACKEND_URL%/api/health'; exit 2 }; " ^
  "if (-not $fOk) { Write-Host '       [FAIL] Frontend did not respond on %FRONTEND_URL%/'; exit 3 }; " ^
  "exit 0"

if errorlevel 1 (
  echo.
  echo [ERROR] One or more servers failed health verification.
  echo         Check the RoadSoS Backend / Frontend terminal windows for details.
  goto :fail
)

if "%NO_BROWSER%"=="0" (
  echo [4/4] Opening %FRONTEND_URL% in your default browser...
  start "" "%FRONTEND_URL%"
) else (
  echo [4/4] Skipping browser launch --no-browser flag set.
)

echo.
echo ========================================================
echo   RoadSoS is LIVE!
echo   App (Vite):     %FRONTEND_URL%
echo   Backend API:    %BACKEND_URL%
echo   Swagger Docs:   %BACKEND_URL%/docs
echo   To stop all:    run stop.bat
echo ========================================================
exit /b 0

:fail
echo.
if "%NO_PAUSE%"=="0" pause
exit /b 1
