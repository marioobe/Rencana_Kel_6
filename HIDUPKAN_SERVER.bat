@echo off
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo Folder .venv tidak ditemukan.
  echo Jalankan dari folder proyek asal atau buat venv terlebih dahulu.
  pause
  exit /b 1
)
start "Rencana Server" cmd /k ".venv\Scripts\python.exe -B run.py"
powershell -NoProfile -Command "Start-Sleep -Seconds 2"
start "" "http://127.0.0.1:5001"
exit /b 0
