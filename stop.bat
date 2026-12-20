@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "QUIET=0"
set "NO_PAUSE=0"
for %%A in (%*) do (
  if /I "%%~A"=="--quiet" set "QUIET=1"
  if /I "%%~A"=="--no-pause" set "NO_PAUSE=1"
)

if "%QUIET%"=="0" (
  echo ========================================================
  echo   RoadSoS 2027 - Stopping All Servers ^& Terminals
  echo ========================================================
  echo.
)

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$quiet = ('%QUIET%' -eq '1'); " ^
  "$killed = New-Object System.Collections.Generic.HashSet[int]; " ^
  "function Kill-Tree([int]$procId, [string]$label) { " ^
  "  if ($procId -le 4 -or $procId -eq $PID) { return }; " ^
  "  if ($killed.Add($procId)) { " ^
  "    cmd /c ('taskkill /PID ' + $procId + ' /T /F >nul 2>&1') | Out-Null; " ^
  "    if (-not $quiet) { Write-Host ('       [STOPPED] ' + $label + ' (PID ' + $procId + ')') } " ^
  "  } " ^
  "}; " ^
  "Get-NetTCPConnection -LocalPort 8000,5173 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { " ^
  "  Kill-Tree -procId $_.OwningProcess -label ('Port ' + $_.LocalPort + ' listener') " ^
  "}; " ^
  "Get-Process -ErrorAction SilentlyContinue | Where-Object { " ^
  "  $_.MainWindowTitle -like '*RoadSoS Backend*' -or $_.MainWindowTitle -like '*RoadSoS Frontend*' " ^
  "} | ForEach-Object { " ^
  "  Kill-Tree -procId $_.Id -label ('Terminal ' + $_.MainWindowTitle) " ^
  "}; " ^
  "Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { " ^
  "  ($_.Name -match '^(python|node|cmd)\.exe$') -and ( " ^
  "    ($_.CommandLine -match 'uvicorn\s+backend\.main:app') -or " ^
  "    ($_.CommandLine -match 'RoadSoS (Backend|Frontend)') -or " ^
  "    ($_.CommandLine -match 'Road-Safety-2027.*vite') " ^
  "  ) " ^
  "} | ForEach-Object { " ^
  "  Kill-Tree -procId $_.ProcessId -label ('Process ' + $_.Name) " ^
  "}; " ^
  "Start-Sleep -Milliseconds 400; " ^
  "$left = @(Get-NetTCPConnection -LocalPort 8000,5173 -State Listen -ErrorAction SilentlyContinue); " ^
  "if ($left.Count -gt 0) { " ^
  "  Write-Host '       [WARN] Ports still busy:' ($left.LocalPort -join ', '); exit 1 " ^
  "}; " ^
  "if (-not $quiet) { " ^
  "  if ($killed.Count -eq 0) { Write-Host '       No running RoadSoS servers or terminals found.' }; " ^
  "  Write-Host '       [OK] Ports 8000 and 5173 are free.' " ^
  "}; " ^
  "exit 0"

set "RC=%ERRORLEVEL%"
if "%QUIET%"=="0" (
  echo.
  if "%RC%"=="0" (
    echo All RoadSoS servers and terminals have been stopped.
  ) else (
    echo [WARN] One or more ports may still be in use.
  )
)
exit /b %RC%
