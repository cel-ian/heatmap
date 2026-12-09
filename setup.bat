@echo off
rem First-time setup: choose your apps and connect them. Installs Python first if needed.
cd /d "%~dp0"
call "%~dp0tools\find-python.bat"
if errorlevel 1 goto :end
"%PY%" %PYARGS% heatmap.py setup
if errorlevel 1 goto :failed
goto :end

:failed
echo.
echo The setup stopped with an error: see the message above.
:end
pause
