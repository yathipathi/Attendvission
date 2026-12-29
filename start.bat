@echo off
setlocal
set "DATABASE_URL="
set "AV_HOME="
set "AV_DATABASE=local"
if /I "%~1"=="neon" set "AV_DATABASE=neon"
echo AttendVision database %AV_DATABASE%
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe python -m venv .venv
if not exist .venv\Scripts\python.exe py -3.12 -m venv .venv
if not exist .venv\Scripts\python.exe goto fail
call .venv\Scripts\activate.bat
fc /b requirements.txt .venv\installed.txt >nul 2>&1
if errorlevel 1 (
 python -m pip install -r requirements.txt || goto fail
 copy /y requirements.txt .venv\installed.txt >nul
)
python -m pip check || goto fail
python launch.py
if not errorlevel 1 exit /b 0
:fail
echo Startup failed. See the message above.
pause
exit /b 1
