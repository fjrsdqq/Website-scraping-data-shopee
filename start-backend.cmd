@echo off
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Python tidak ditemukan di PATH.
  echo Install Python 3.10+ lalu jalankan: pip install -r backend/requirements.txt
  pause
  exit /b 1
)
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
