@echo off
title THRYX - Install video tools
cd /d C:\THRYX\backend
echo Ini-install ang yt-dlp at youtube-transcript-api...
.venv\Scripts\python.exe -m pip install -U yt-dlp youtube-transcript-api
echo.
echo ===== TAPOS =====
pause
