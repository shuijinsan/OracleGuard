@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo [OracleGuard] .venv not found. Run setup.bat first.
  pause
  exit /b 1
)

set "PYTHONPATH=%CD%"
set "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1"
echo [OracleGuard] Starting local dashboard at http://127.0.0.1:8765
".venv\Scripts\python.exe" -m oracle_guard.agent serve
pause
