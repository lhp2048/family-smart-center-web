@echo off
setlocal EnableExtensions
rem MXOnePeer / portal: service.bat <action>
rem Extra args after the action are ignored.

cd /d "%~dp0"

if "%~1"=="" goto :usage

if not defined PORT set "PORT=18024"

if /i "%~1"=="install" (
  call "%~dp0scripts\install_service_win.bat"
  if errorlevel 1 exit /b %ERRORLEVEL%
  echo installed
  exit /b 0
)
if /i "%~1"=="start" (
  call "%~dp0scripts\start_service_win.bat"
  if errorlevel 1 exit /b %ERRORLEVEL%
  echo started
  exit /b 0
)
if /i "%~1"=="stop" (
  call "%~dp0scripts\stop_service_win.bat"
  if errorlevel 1 exit /b %ERRORLEVEL%
  echo stopped
  exit /b 0
)
if /i "%~1"=="restart" (
  call "%~dp0scripts\restart_service_win.bat"
  if errorlevel 1 exit /b %ERRORLEVEL%
  echo started
  exit /b 0
)
if /i "%~1"=="status" (
  call "%~dp0scripts\install_service_win.bat" --status
  if errorlevel 1 exit /b %ERRORLEVEL%
  netstat -an | findstr ":%PORT%" | findstr /I "LISTENING" >nul
  if errorlevel 1 (echo stopped) else (echo running)
  exit /b 0
)
if /i "%~1"=="uninstall" (
  call "%~dp0scripts\install_service_win.bat" --uninstall
  if errorlevel 1 exit /b %ERRORLEVEL%
  echo uninstalled
  exit /b 0
)

echo Unknown action: %~1
goto :usage

:usage
echo Usage: service.bat install^|start^|stop^|restart^|status^|uninstall
exit /b 1
