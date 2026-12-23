@echo off
setlocal
cd /d "%~dp0"
title NICHE - Setup
if not exist "app.py" (
  echo ERROR: Put these launcher files in the NICHE source root, beside app.py.
  goto fail
)
if not exist "data\ai-merchant-revenue-assurance\data\revenue_assurance.sqlite" (
  echo ERROR: Missing authorized BTC SQLite dataset. See HUONG_DAN_KHOI_DONG.md.
  goto fail
)
if not exist "data\ai-merchant-revenue-assurance\practice_set\practice_t2_payouts.csv" (
  echo ERROR: Missing authorized BTC practice CSV. See HUONG_DAN_KHOI_DONG.md.
  goto fail
)
if exist ".venv\Scripts\python.exe" goto setup
where py >nul 2>nul
if not errorlevel 1 (
  py -3.13 -m venv .venv
  if not errorlevel 1 goto setup
)
where python >nul 2>nul
if errorlevel 1 (
  echo ERROR: Install Python 3.13 first.
  goto fail
)
python --version
python -c "import sys; sys.exit(0 if sys.version_info[:2]==(3,13) else 1)"
if errorlevel 1 (
  echo ERROR: Fresh Windows setup requires Python 3.13.
  goto fail
)
python -m venv .venv
if errorlevel 1 goto fail
:setup
".venv\Scripts\python.exe" scripts\niche_launcher.py setup
if errorlevel 1 goto fail
pause
exit /b 0
:fail
echo Setup did not complete.
pause
exit /b 1
