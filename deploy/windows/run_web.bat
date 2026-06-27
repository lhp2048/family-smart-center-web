@echo off
setlocal EnableExtensions
rem Background portal process (for scheduled task)
cd /d "%~dp0.."
set "APP_ROOT=%CD%"

if exist "%APP_ROOT%\.env" (
  for /f "usebackq eol=# tokens=1,* delims==" %%a in ("%APP_ROOT%\.env") do (
    if /i "%%a"=="PORT" set "PORT=%%b"
    if /i "%%a"=="HOST" set "HOST=%%b"
  )
)

if not defined HOST (
  set "HOST=0.0.0.0"
  if defined PORTAL_BIND set "HOST=%PORTAL_BIND%"
)
if not defined PORT set "PORT=18024"

set "PY=%APP_ROOT%\.venv\Scripts\python.exe"
if not exist "%PY%" exit /b 1
set "PORTAL_ROOT=%APP_ROOT%"
start "" /B "%PY%" "%APP_ROOT%\portal_server.py" --host %HOST% --port %PORT% --root "%APP_ROOT%"
exit /b 0
