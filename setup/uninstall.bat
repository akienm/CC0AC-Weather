@echo off
rem CC0AC-Weather for Windows: double-click to uninstall. It sends the hub back to AcuRite first.
if not exist "%~dp0uninstall.ps1" (
  echo.
  echo uninstall.ps1 is missing beside this file.
  echo Unzip the whole download first: right-click it, Extract All, then run uninstall.bat from the new folder.
  echo.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0uninstall.ps1"
