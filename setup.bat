@echo off
rem First-time setup: choose your apps and connect them.
cd /d "%~dp0"
python heatmap.py setup
if errorlevel 1 (
  echo.
  echo Setup failed. Is Python installed? See README.md.
)
pause
