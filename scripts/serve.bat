@echo off
setlocal EnableExtensions
rem Run portal from dist/ (no hot reload; run build.bat after editing public/)
rem Usage: scripts\serve.bat [root_dir]

cd /d "%~dp0.."
set "WEB_ROOT=%CD%"
if "%~1"=="" (
  set "ROOT=%WEB_ROOT%\dist"
) else (
  set "ROOT=%~1"
)
set "HOST=0.0.0.0"
if not defined PORT set "PORT=18024"
set "PY=%WEB_ROOT%\.venv\Scripts\python.exe"

if not exist "%ROOT%\portal_server.py" set "ROOT=%WEB_ROOT%"
if not exist "%ROOT%\portal_server.py" (
  echo [portal_server.py not found] running build.bat ...
  call "%WEB_ROOT%\scripts\build.bat"
  if errorlevel 1 exit /b 1
  set "ROOT=%WEB_ROOT%\dist"
)

if not exist "%PY%" (
  call "%WEB_ROOT%\scripts\setup_venv.bat"
  if errorlevel 1 exit /b 1
)

"%PY%" -m pip install -r "%WEB_ROOT%\requirements.txt" -q

set "PORTAL_ROOT=%ROOT%"
echo Portal: http://127.0.0.1:%PORT%/
echo Root: %ROOT%
"%PY%" "%WEB_ROOT%\portal_server.py" --host %HOST% --port %PORT% --root "%ROOT%"
exit /b %ERRORLEVEL%
