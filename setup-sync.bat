@echo off
rem One-time setup: connects the heatmap to Strava's free API and schedules an hourly sync.
cd /d "%~dp0"
python strava_sync.py --setup
if errorlevel 1 (
  echo.
  echo Setup failed. Details in sync.log.
  pause
  exit /b 1
)
echo.
echo Done. Your heatmap now updates by itself every hour.
start "" "heatmap.html"
pause
