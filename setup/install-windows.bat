@echo off
rem CC0AC-Weather for Windows: double-click to install or update. It runs the installer from GitHub.
powershell -NoExit -ExecutionPolicy Bypass -c "irm https://raw.githubusercontent.com/akienm/CC0AC-Weather/main/setup/install.ps1 | iex"
