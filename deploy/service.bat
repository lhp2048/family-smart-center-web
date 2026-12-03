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
  call :write_record
  if errorlevel 1 exit /b 1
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
  call :remove_record
  echo uninstalled
  exit /b 0
)

echo Unknown action: %~1
goto :usage

:usage
echo Usage: service.bat install^|start^|stop^|restart^|status^|uninstall
exit /b 1

:write_record
powershell -NoProfile -ExecutionPolicy Bypass -Command "$root='%~dp0'.TrimEnd('\'); $m=Get-Content -Raw -Encoding UTF8 (Join-Path $root 'product.json') | ConvertFrom-Json; $id=[string]$m.id; if ($id -notmatch '^[A-Za-z0-9_-]+$') { exit 1 }; $dir=if ($env:MXONEPEER_SERVICES_DIR) { $env:MXONEPEER_SERVICES_DIR } else { Join-Path $env:USERPROFILE '.mxonepeer\services' }; New-Item -ItemType Directory -Force -Path $dir | Out-Null; $path=Join-Path $dir ($id+'.json'); $now=[DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ'); $installed=$now; if (Test-Path $path) { try { $old=Get-Content -Raw -Encoding UTF8 $path | ConvertFrom-Json; if ($old.installedAt) { $installed=[string]$old.installedAt } } catch {} }; $port=0; if ($m.port) { $port=[int]$m.port }; $health='/'; if ($m.healthPath) { $health=[string]$m.healthPath }; $record=[ordered]@{ productId=$id; title=[string]$m.title; subtitle=[string]$m.subtitle; version=[string]$m.version; installDir=$root; port=$port; healthPath=$health; serviceScript='service.bat'; installedAt=$installed; updatedAt=$now }; [IO.File]::WriteAllText($path, ($record | ConvertTo-Json -Compress))"
exit /b %ERRORLEVEL%

:remove_record
powershell -NoProfile -ExecutionPolicy Bypass -Command "$m=Get-Content -Raw -Encoding UTF8 '%~dp0product.json' | ConvertFrom-Json; $id=[string]$m.id; if ($id -match '^[A-Za-z0-9_-]+$') { $dir=if ($env:MXONEPEER_SERVICES_DIR) { $env:MXONEPEER_SERVICES_DIR } else { Join-Path $env:USERPROFILE '.mxonepeer\services' }; Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path $dir ($id+'.json')) }"
exit /b 0
