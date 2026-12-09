@echo off
rem Finds Python 3.10 or newer and sets PY (and PYARGS). If it is missing, offers to install it (free).
rem Used by setup.bat and update.bat:  call tools\find-python.bat  then  "%PY%" %PYARGS% heatmap.py ...
rem Labels and goto only (no blocks in brackets): an echo with a bracket inside a block breaks cmd.
call :find
if defined PY exit /b 0

echo.
echo Heatmap needs Python, a free program, and it is not on this computer yet.
echo.
choice /c YN /m "Install Python now (free, about 2 minutes)"
if errorlevel 2 goto :declined

where winget >nul 2>&1
if errorlevel 1 goto :manual
echo.
echo Installing Python from Microsoft's app catalog... Windows may ask you to confirm.
echo.
winget install -e --id Python.Python.3.13 --scope user --accept-package-agreements --accept-source-agreements
call :find
if defined PY goto :installed

:manual
echo.
echo Your browser opens python.org. There:
echo   1. Click the yellow "Download Python" button, then open the downloaded file.
echo   2. At the bottom, tick "Add python.exe to PATH", then click "Install Now".
echo   3. When it says "Setup was successful", come back to this window.
start "" "https://www.python.org/downloads/windows/"
:wait
echo.
pause
call :find
if defined PY goto :installed
echo Python is not found yet. Finish the installer, then press a key here again.
goto :wait

:installed
echo.
echo Python is installed. Continuing...
echo.
exit /b 0

:declined
echo.
echo No problem. Install Python from https://www.python.org/downloads/ when you like,
echo then double-click this file again.
exit /b 1

rem --- helpers ---
:find
set "PY="
set "PYARGS="
call :try py -3
if defined PY exit /b 0
rem "python" may be the Microsoft Store shortcut, which is not Python: :try checks it really runs
call :try python
if defined PY exit /b 0
rem just installed: this window does not see the new PATH yet, so look in the usual folders
call :try "%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" -3
if defined PY exit /b 0
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if not defined PY call :try "%%D\python.exe"
exit /b 0

rem "call" so .bat shims (pyenv-win) return here too
:try
call "%~1" %2 -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if errorlevel 1 exit /b 0
set "PY=%~1"
set "PYARGS=%~2"
exit /b 0
