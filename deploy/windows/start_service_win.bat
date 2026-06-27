@echo off
setlocal EnableExtensions
rem Start portal (foreground). Run from install dir after setup_venv.bat
rem Usage: scripts\start_service_win.bat

cd /d "%~dp0.."
set "APP_ROOT=%CD%"
set "HOST=0.0.0.0"
if not defined PORT set "PORT=18024"
set "PY=%APP_ROOT%\.venv\Scripts\python.exe"

if not exist "%APP_ROOT%\portal_server.py" (
  echo ERROR: portal_server.py not found in %APP_ROOT%
  exit /b 1
)

if not exist "%PY%" (
  echo [.venv missing] running setup_venv.bat ...
  call "%~dp0setup_venv.bat"
  if errorlevel 1 exit /b 1
)

set "PORTAL_ROOT=%APP_ROOT%"
echo Portal: http://127.0.0.1:%PORT%/
echo Root: %APP_ROOT%
echo Press Ctrl+C to stop
"%PY%" "%APP_ROOT%\portal_server.py" --host %HOST% --port %PORT% --root "%APP_ROOT%"
exit /b %ERRORLEVEL%
