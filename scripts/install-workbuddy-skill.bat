@echo off
setlocal EnableExtensions
set "SRC=%~dp0..\skills\family-smart-center"
set "DEST=%USERPROFILE%\.workbuddy\skills\family-smart-center"
if not exist "%SRC%\SKILL.md" (
  echo ERROR: missing %SRC%\SKILL.md
  exit /b 1
)
mkdir "%DEST%" 2>nul
copy /Y "%SRC%\SKILL.md" "%DEST%\SKILL.md" >nul
echo Installed WorkBuddy Skill: %DEST%
echo Restart WorkBuddy.
exit /b 0
