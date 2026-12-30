@echo off
rem Double-click to start Tapedeck. The first run installs what it needs into .venv.
cd /d "%~dp0"

if exist .venv\Scripts\tapedeck.exe goto run

echo Setting up Tapedeck. This takes a minute, and only happens once.
python -m venv .venv || goto failed
.venv\Scripts\python -m pip install --quiet --disable-pip-version-check -e . || goto failed

:run
start "" .venv\Scripts\tapedeck.exe
exit /b

:failed
echo.
echo Setup didn't finish. Tapedeck needs Python 3.11 or newer from python.org.
pause
