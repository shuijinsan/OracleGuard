@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
  echo [OracleGuard] Python launcher "py" was not found. Install Python 3.13 first.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo [OracleGuard] Creating virtual environment...
  py -3.13 -m venv .venv
)

echo [OracleGuard] Installing dependencies...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
echo [OracleGuard] Done. Run run_demo.bat or start_dashboard.bat.
pause
