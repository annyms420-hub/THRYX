@echo off
echo Starting THRYX...
tasklist | find /i "ollama" >nul || start "Ollama" ollama serve
start "THRYX Backend" cmd /k "cd /d C:\THRYX\backend && py main.py"
start "THRYX Dashboard" cmd /k "cd /d C:\THRYX\desktop\thryx-app && npm.cmd run dev"
timeout /t 6 /nobreak >nul
start "" http://localhost:5173
