@echo off
rem Sync, import new exports, rebuild and open your heatmap. Installs Python first if needed.
cd /d "%~dp0"
call "%~dp0tools\find-python.bat"
if errorlevel 1 goto :failed
"%PY%" %PYARGS% heatmap.py update --open
if errorlevel 1 goto :failed
exit /b 0

:failed
pause
