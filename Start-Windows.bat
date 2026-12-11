@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
    py -3 updater.py
    goto :end
)
where python >nul 2>nul
if not errorlevel 1 (
    python updater.py
    goto :end
)
echo Python 3.9+ not found. Download it from https://www.python.org/downloads/
echo During installation, select "Add Python to PATH".
:end
echo.
pause
