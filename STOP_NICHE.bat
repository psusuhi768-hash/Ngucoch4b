@echo off
setlocal
cd /d "%~dp0"
title NICHE - STOP
if not exist ".venv\Scripts\python.exe" (
  echo ERROR: Run SETUP.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" scripts\niche_launcher.py stop
set "RESULT=%ERRORLEVEL%"
pause
exit /b %RESULT%
