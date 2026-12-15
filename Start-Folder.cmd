@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
  python -m freefall --folder
) else (
  py -3 -m freefall --folder
)
if errorlevel 1 (
  echo Check that Python 3.11 or newer is installed. See GUIDE.txt for setup.
  pause
)
