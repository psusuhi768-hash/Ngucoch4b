@echo off
setlocal
cd /d "%~dp0"
title NICHE - LOGIN
if not exist ".venv\Scripts\python.exe" (
  echo ERROR: Run SETUP.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" scripts\niche_launcher.py login
set "RESULT=%ERRORLEVEL%"
pause
exit /b %RESULT%
