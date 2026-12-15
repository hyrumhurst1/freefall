@echo off
setlocal
cd /d "%~dp0"
call Setup.cmd %*
if errorlevel 1 (
  echo See GUIDE.txt for setup.
  pause
  exit /b 1
)
