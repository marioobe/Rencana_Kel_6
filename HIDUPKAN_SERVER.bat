@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto run
if exist "..\.venv\Scripts\python.exe" (
  cd /d "%~dp0.."
  goto run
)
echo Folder .venv tidak ditemukan.
echo Buat virtualenv terlebih dahulu:
echo   python -m venv .venv
echo   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
pause
exit /b 1
:run
start "Rencana Server" cmd /k ".venv\Scripts\python.exe -B run.py"
powershell -NoProfile -Command "Start-Sleep -Seconds 2"
start "" "http://127.0.0.1:5001"
exit /b 0
