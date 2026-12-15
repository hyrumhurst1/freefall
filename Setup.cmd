@echo off
setlocal
cd /d "%~dp0"
where.exe py.exe >nul 2>&1
if errorlevel 1 goto fallback
py -3 -I -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
if errorlevel 1 goto fallback
py -3 -E -s -B setup_freefall.py %*
exit /b %errorlevel%
:fallback
where.exe python.exe >nul 2>&1
if errorlevel 1 goto missing
python -I -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
if errorlevel 1 goto missing
python -E -s -B setup_freefall.py %*
exit /b %errorlevel%
:missing
echo Freefall needs Python 3.11 or newer. Install Python for Windows from https://www.python.org/downloads/windows/ and rerun Setup.cmd.
exit /b 1
