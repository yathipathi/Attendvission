@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -File "%~dp0start-nearby.ps1"
pause
