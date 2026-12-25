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
echo [OracleGuard] Running S01 diagnosis, authorized repair and reverification...
".venv\Scripts\python.exe" -m oracle_guard.agent demo --authorize-repair
pause
