@echo off
setlocal EnableExtensions
set "SRC=%~dp0..\skills\family-smart-center"
set "DEST=%USERPROFILE%\.cursor\skills\family-smart-center"
if not exist "%SRC%\SKILL.md" (
  echo ERROR: missing %SRC%\SKILL.md
  exit /b 1
)
mkdir "%DEST%" 2>nul
copy /Y "%SRC%\SKILL.md" "%DEST%\SKILL.md" >nul
echo Installed Cursor Skill: %DEST%
echo Restart Cursor.
exit /b 0
