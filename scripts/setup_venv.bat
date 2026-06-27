@echo off
setlocal EnableExtensions
rem Create .venv and install requirements (Python 3.10+)
rem Usage: scripts\setup_venv.bat

cd /d "%~dp0.."
set "WEB_ROOT=%CD%"

call "%WEB_ROOT%\deploy\windows\resolve_python.bat"
if errorlevel 1 exit /b 1

if exist "%WEB_ROOT%\.venv\Scripts\python.exe" (
  "%WEB_ROOT%\.venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
  if errorlevel 1 (
    echo Removing old .venv - Python version too old
    rmdir /s /q "%WEB_ROOT%\.venv"
  )
)

if not exist "%WEB_ROOT%\.venv\Scripts\python.exe" (
  echo Creating venv...
  %PY_BOOTSTRAP% -m venv "%WEB_ROOT%\.venv"
  if errorlevel 1 exit /b 1
)

"%WEB_ROOT%\.venv\Scripts\python.exe" -m pip install -U pip
"%WEB_ROOT%\.venv\Scripts\python.exe" -m pip install -r "%WEB_ROOT%\requirements.txt"
echo Done: %WEB_ROOT%\.venv

endlocal
