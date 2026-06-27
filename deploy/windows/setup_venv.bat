@echo off
setlocal EnableExtensions
rem Create .venv in portal install directory (Python 3.10+)
rem Usage: scripts\setup_venv.bat

cd /d "%~dp0.."
set "APP_ROOT=%CD%"

call "%~dp0resolve_python.bat"
if errorlevel 1 exit /b 1

if exist "%APP_ROOT%\.venv\Scripts\python.exe" (
  "%APP_ROOT%\.venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
  if errorlevel 1 (
    echo Removing old .venv - Python version too old
    rmdir /s /q "%APP_ROOT%\.venv"
  )
)

if not exist "%APP_ROOT%\.venv\Scripts\python.exe" (
  echo Creating venv...
  %PY_BOOTSTRAP% -m venv "%APP_ROOT%\.venv"
  if errorlevel 1 exit /b 1
)

"%APP_ROOT%\.venv\Scripts\python.exe" -m pip install -U pip
"%APP_ROOT%\.venv\Scripts\python.exe" -m pip install -r "%APP_ROOT%\requirements.txt"

if exist "%APP_ROOT%\scripts\ensure_portal_env.py" (
  "%APP_ROOT%\.venv\Scripts\python.exe" "%APP_ROOT%\scripts\ensure_portal_env.py" --root "%APP_ROOT%"
) else if not exist "%APP_ROOT%\.env" if exist "%APP_ROOT%\.env.example" (
  copy /Y "%APP_ROOT%\.env.example" "%APP_ROOT%\.env" >nul
  echo Created .env from .env.example
)

echo Done: %APP_ROOT%\.venv
exit /b 0
