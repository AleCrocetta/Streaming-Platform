@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
  py -3 "%~dp0scripts\welcome.py"
  goto :end
)
where python >nul 2>nul
if not errorlevel 1 (
  python "%~dp0scripts\welcome.py"
  goto :end
)
echo Python 3.9 or newer is required. Get it from https://www.python.org/downloads/
echo Enable Add Python to PATH in the installer.
:end
pause
