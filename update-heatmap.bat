@echo off
rem Rebuilds heatmap.html from the Strava tracks + any files in add-tracks\, then opens it.
cd /d "%~dp0"
python build_heatmap.py
if errorlevel 1 (
  echo.
  echo Something went wrong, see the message above.
  pause
  exit /b 1
)
start "" "heatmap.html"
timeout /t 4 >nul
