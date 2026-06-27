@echo off
setlocal EnableExtensions
rem Local dev: hot reload, serves public/ + server/
rem Usage: scripts\dev.bat

cd /d "%~dp0.."
set "WEB_ROOT=%CD%"
set "HOST=127.0.0.1"
if not defined PORT set "PORT=18024"
set "ROOT=%WEB_ROOT%"
set "PY=%WEB_ROOT%\.venv\Scripts\python.exe"

if not exist "%PY%" (
  echo [.venv missing] running setup_venv.bat ...
  call "%WEB_ROOT%\scripts\setup_venv.bat"
  if errorlevel 1 exit /b 1
)

"%PY%" -m pip install -r "%WEB_ROOT%\requirements.txt" -q

echo Stopping process on port %PORT% ...
call :kill_port

set "PORTAL_ROOT=%ROOT%"
set "PORTAL_DEV=1"
set "PYTHONUNBUFFERED=1"

echo ========================================
echo Family Smart Center Web Portal [DEV]
echo Root:   %ROOT%
echo Static: %ROOT%\public\
echo URL:    http://%HOST%:%PORT%/
echo Deploy: http://%HOST%:%PORT%/deploy.html
echo Edit public/ or server/ for auto reload
echo Press Ctrl+C to stop (cleans port %PORT%)
echo ========================================

"%PY%" "%WEB_ROOT%\scripts\run_dev.py"
set "EXIT_CODE=%ERRORLEVEL%"
call :kill_port
exit /b %EXIT_CODE%

:kill_port
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":%PORT%" ^| findstr "LISTENING"') do (
  taskkill /F /T /PID %%a >nul 2>&1
)
exit /b 0
