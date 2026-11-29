@echo off
title THRYX Launcher
echo Starting THRYX...

tasklist /FI "IMAGENAME eq ollama.exe" | find /I "ollama.exe" >nul || start "" "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe"

start "THRYX Backend" cmd /k "cd /d C:\THRYX\backend && .venv\Scripts\python.exe main.py"
timeout /t 3 /nobreak >nul

start "THRYX Dashboard" cmd /k "cd /d C:\THRYX\desktop\thryx-app && npm run dev"
timeout /t 5 /nobreak >nul

start http://localhost:5173