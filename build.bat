@echo off
rem Builds dist\Tapedeck.exe with the latest yt-dlp and ffmpeg inside. Needs Python 3.11 or newer.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe python -m venv .venv || goto failed
.venv\Scripts\python -m pip install --quiet --disable-pip-version-check --upgrade --upgrade-strategy eager -e .[build] || goto failed
.venv\Scripts\python tools\get_ffmpeg.py || goto failed
.venv\Scripts\python -m PyInstaller --noconfirm --log-level WARN Tapedeck.spec || goto failed
echo Done: %cd%\dist\Tapedeck.exe
exit /b

:failed
echo The build didn't finish. The messages above say why.
pause
exit /b 1
