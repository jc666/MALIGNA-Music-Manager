@echo off
setlocal
cd /d "%~dp0"
set "PY="
py -3 --version >nul 2>nul && set "PY=py -3"
if not defined PY python --version >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python isn't installed. Run "Build exe.bat" first, it installs it.
  pause
  exit /b 1
)
if not exist ".build-env\Scripts\python.exe" (
  echo Setting up for the first run...
  %PY% -m venv .build-env
  ".build-env\Scripts\python.exe" -m pip install -r requirements.txt
)
start "" ".build-env\Scripts\pythonw.exe" track_organizer.py
