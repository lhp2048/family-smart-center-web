@echo off

setlocal EnableExtensions



rem Assemble family_smart_center_web dist (portal static pages + Python server)

rem Usage: scripts\build.bat



set "SCRIPT_DIR=%~dp0"

set "WEB_ROOT=%SCRIPT_DIR%.."

set "DIST=%WEB_ROOT%\dist"



cd /d "%WEB_ROOT%"



set "PYTHON=python"

if exist "%WEB_ROOT%\.venv\Scripts\python.exe" set "PYTHON=%WEB_ROOT%\.venv\Scripts\python.exe"



if exist "%DIST%" rmdir /s /q "%DIST%"

mkdir "%DIST%"

mkdir "%DIST%\scripts"

mkdir "%DIST%\data"



xcopy /E /I /Y "%WEB_ROOT%\public\*" "%DIST%\" >nul

xcopy /E /I /Y "%WEB_ROOT%\server" "%DIST%\server\" >nul

for /d /r "%DIST%\server" %%D in (__pycache__) do @if exist "%%D" rmdir /s /q "%%D" 2>nul

copy /Y "%WEB_ROOT%\portal_server.py" "%DIST%\portal_server.py" >nul

copy /Y "%WEB_ROOT%\requirements.txt" "%DIST%\requirements.txt" >nul

copy /Y "%WEB_ROOT%\product.json" "%DIST%\product.json" >nul

copy /Y "%WEB_ROOT%\site-config.example.json" "%DIST%\site-config.example.json" >nul

copy /Y "%WEB_ROOT%\.env.example" "%DIST%\.env.example" >nul

copy /Y "%WEB_ROOT%\scripts\ensure_portal_env.py" "%DIST%\scripts\ensure_portal_env.py" >nul
copy /Y "%WEB_ROOT%\scripts\install-workbuddy-skill.sh" "%DIST%\scripts\" >nul
copy /Y "%WEB_ROOT%\scripts\install-skill.sh" "%DIST%\scripts\" >nul
copy /Y "%WEB_ROOT%\scripts\install-workbuddy-skill.bat" "%DIST%\scripts\" >nul
copy /Y "%WEB_ROOT%\scripts\install-skill.bat" "%DIST%\scripts\" >nul
mkdir "%DIST%\skills" 2>nul
xcopy /E /I /Y "%WEB_ROOT%\skills\family-smart-center" "%DIST%\skills\family-smart-center\" >nul

if exist "%WEB_ROOT%\site-config.json" (

  copy /Y "%WEB_ROOT%\site-config.json" "%DIST%\site-config.json" >nul

) else (

  copy /Y "%WEB_ROOT%\site-config.example.json" "%DIST%\site-config.json" >nul

)



copy /Y "%WEB_ROOT%\deploy\INSTALL.txt" "%DIST%\INSTALL.txt" >nul

for %%F in (service install) do (
  if exist "%WEB_ROOT%\deploy\%%F.bat" copy /Y "%WEB_ROOT%\deploy\%%F.bat" "%DIST%\%%F.bat" >nul
  if exist "%WEB_ROOT%\deploy\%%F.sh" copy /Y "%WEB_ROOT%\deploy\%%F.sh" "%DIST%\%%F.sh" >nul
)

copy /Y "%WEB_ROOT%\deploy\windows\*.bat" "%DIST%\scripts\" >nul

copy /Y "%WEB_ROOT%\deploy\linux\*.sh" "%DIST%\scripts\" >nul

copy /Y "%WEB_ROOT%\deploy\mac\*.sh" "%DIST%\scripts\" >nul

if exist "%WEB_ROOT%\deploy\lib" (
  mkdir "%DIST%\scripts\lib" 2>nul
  copy /Y "%WEB_ROOT%\deploy\lib\*.sh" "%DIST%\scripts\lib\" >nul
)

"%PYTHON%" "%SCRIPT_DIR%normalize_shell.py" "%WEB_ROOT%\deploy" "%SCRIPT_DIR%" "%DIST%"
if errorlevel 1 exit /b 1

"%PYTHON%" "%SCRIPT_DIR%validate_manifest.py" "%WEB_ROOT%\product.json" --dist "%DIST%"
if errorlevel 1 exit /b 1



echo.

echo Done: %DIST%

echo Pack:  scripts\pack.bat

echo Deploy: see dist\INSTALL.txt (Windows / Linux / macOS)



endlocal


