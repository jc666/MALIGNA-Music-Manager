@echo off
setlocal
cd /d "%~dp0"
title Building MALIGNA Music Manager

rem ---- find Python (installs it with winget if it's missing) ----
set "PY="
py -3 --version >nul 2>nul && set "PY=py -3"
if not defined PY python --version >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python isn't installed. Installing Python 3.12 with winget...
  winget install -e --id Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements
  if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set "PY=%LocalAppData%\Programs\Python\Python312\python.exe"
)
if not defined PY (
  echo.
  echo Couldn't find or install Python.
  echo Install it from the Microsoft Store ^(search "Python 3.12"^), then run this file again.
  pause
  exit /b 1
)

echo Using: %PY%
echo.
echo [1/3] Setting up a private build environment...
if not exist ".build-env\Scripts\python.exe" %PY% -m venv .build-env || goto fail
set "VPY=.build-env\Scripts\python.exe"

echo [2/3] Installing PySide6, mutagen, send2trash, PyInstaller (first time takes a few minutes)...
"%VPY%" -m pip install --upgrade pip >nul
"%VPY%" -m pip install -r requirements.txt pyinstaller || goto fail

echo [3/3] Building MALIGNA Music Manager.exe...
"%VPY%" -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "MALIGNA Music Manager" --icon icon.ico ^
  --add-data "icon.ico;." --add-data "icon.png;." --add-data "OpenSans-Semibold.ttf;." ^
  --collect-all imageio_ffmpeg --exclude-module tkinter ^
  track_organizer.py || goto fail

copy /y "dist\MALIGNA Music Manager.exe" "MALIGNA Music Manager.exe" >nul
echo.
echo Done: "%~dp0MALIGNA Music Manager.exe"
explorer /select,"%~dp0MALIGNA Music Manager.exe"
pause
exit /b 0

:fail
echo.
echo Build failed. Scroll up to see the error.
pause
exit /b 1
