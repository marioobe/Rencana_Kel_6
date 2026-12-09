@echo off
setlocal
powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 5001 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }"
echo Server pada port 5001 dihentikan.
powershell -NoProfile -Command "Start-Sleep -Seconds 1"
exit /b 0
