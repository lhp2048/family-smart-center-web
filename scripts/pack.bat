@echo off
setlocal EnableExtensions

rem Build dist from public/, then pack zip + validate manifest + write package-index
rem Usage: scripts\pack.bat

set "SCRIPT_DIR=%~dp0"
set "WEB_ROOT=%SCRIPT_DIR%.."
set "DIST=%WEB_ROOT%\dist"
set "OUT_DIR=%WEB_ROOT%\dist_out"

echo Building dist from public/ ...
call "%SCRIPT_DIR%build.bat"
if errorlevel 1 exit /b 1

if not exist "%DIST%\index.html" (
  echo ERROR: %DIST%\index.html not found after build.
  exit /b 1
)

set "PYTHON=python"
if exist "%WEB_ROOT%\.venv\Scripts\python.exe" set "PYTHON=%WEB_ROOT%\.venv\Scripts\python.exe"

"%PYTHON%" "%SCRIPT_DIR%bump_manifest_version.py" --manifest "%WEB_ROOT%\family-product.json" --dist "%DIST%"
if errorlevel 1 exit /b 1

"%PYTHON%" "%SCRIPT_DIR%validate_manifest.py" "%WEB_ROOT%\family-product.json" --dist "%DIST%"
if errorlevel 1 exit /b 1

set "ZIP_NAME=family_smart_center_web.zip"
for /f "usebackq delims=" %%v in (`"%PYTHON%" "%SCRIPT_DIR%read_manifest_field.py" "%WEB_ROOT%\family-product.json" zipNameHint family_smart_center_web.zip`) do set "ZIP_NAME=%%v"

set "ZIP_FILE=%OUT_DIR%\%ZIP_NAME%"
if not exist "%OUT_DIR%" mkdir "%OUT_DIR%"
if exist "%ZIP_FILE%" del /f /q "%ZIP_FILE%"

"%PYTHON%" "%SCRIPT_DIR%make_zip.py" "%DIST%" "%ZIP_FILE%"
if errorlevel 1 exit /b 1

"%PYTHON%" "%SCRIPT_DIR%write_package_info.py" --manifest "%WEB_ROOT%\family-product.json" --zip "%ZIP_FILE%" --dist "%DIST%"
if errorlevel 1 exit /b 1

echo.
echo Packed: %ZIP_FILE%
echo Zip includes rebuilt public/ pages. Upload this file to Mac deploy page.

endlocal
