@echo off
setlocal EnableExtensions
rem Stop portal dev server on PORT (default 18024)
rem Usage: scripts\stop.bat

cd /d "%~dp0.."
if not defined PORT set "PORT=18024"

echo Stopping listeners on port %PORT% ...
call "%CD%\deploy\windows\kill_port_listener.bat" %PORT% python
echo Done.

endlocal
