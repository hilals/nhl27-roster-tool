@echo off
rem NHL 27 Roster Editor - starts the local editor and opens it in your browser.
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Python was not found. Install Python 3.10 or newer from https://www.python.org/downloads/
  echo and tick "Add python.exe to PATH" in the installer, then run this file again.
  pause
  exit /b 1
)
python -c "import lz4, xxhash" 2>nul || python -m pip install lz4 xxhash
python tool\gui\server.py
pause
