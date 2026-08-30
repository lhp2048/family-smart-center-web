@echo off
setlocal EnableExtensions

rem Build dist and pack zip for Mac deployment (pack.bat now builds first)
rem Usage: scripts\build_and_pack.bat

call "%~dp0pack.bat"
if errorlevel 1 exit /b 1

endlocal
