@echo off
setlocal EnableExtensions
rem Stop portal dev server on PORT (default 18024)
rem Usage: scripts\stop.bat

if not defined PORT set "PORT=18024"

echo Stopping listeners on port %PORT% ...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":%PORT%" ^| findstr "LISTENING"') do (
  echo   taskkill PID %%a
  taskkill /F /T /PID %%a >nul 2>&1
)
echo Done.

endlocal
