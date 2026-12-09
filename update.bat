@echo off
rem Sync, import new exports, rebuild and open your heatmap.
cd /d "%~dp0"
python heatmap.py update --open
if errorlevel 1 pause
