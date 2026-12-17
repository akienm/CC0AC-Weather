@echo off
rem CC0AC-Weather for Windows: double-click to install or update.
rem It runs install.ps1 from this same folder; nothing is downloaded and run unseen.
if not exist "%~dp0install.ps1" (
  echo.
  echo install.ps1 is missing beside this file.
  echo Unzip the whole download first: right-click it, Extract All, then run install.bat from the new folder.
  echo.
  pause
  exit /b 1
)
powershell -NoProfile -NoExit -ExecutionPolicy Bypass -File "%~dp0install.ps1"
