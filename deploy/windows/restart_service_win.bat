@echo off
setlocal EnableExtensions
rem Stop then start portal in background (Windows).
rem Usage: scripts\restart_service_win.bat

cd /d "%~dp0.."
set "APP_ROOT=%CD%"
if not defined PORT set "PORT=18024"

if not exist "%APP_ROOT%\portal_server.py" (
  echo ERROR: portal_server.py not found in %APP_ROOT%
  exit /b 1
)

call "%~dp0stop_service_win.bat"
if not exist "%APP_ROOT%\.venv\Scripts\python.exe" (
  call "%~dp0setup_venv.bat"
  if errorlevel 1 exit /b 1
)
call "%~dp0run_web.bat"
timeout /t 2 /nobreak >nul
echo Restarted. Portal: http://127.0.0.1:%PORT%/
exit /b 0
