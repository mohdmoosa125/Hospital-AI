@echo off
rem Double-click to start the backend, open the tunnel and deploy the frontend to Vercel.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0go-live.ps1" %*
pause
