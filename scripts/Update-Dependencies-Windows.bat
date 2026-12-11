@echo off
setlocal
cd /d "%~dp0.."
where py >nul 2>nul
if not errorlevel 1 (
    py -3 scripts\bootstrap.py --update
    goto :end
)
where python >nul 2>nul
if not errorlevel 1 (
    python scripts\bootstrap.py --update
    goto :end
)
echo Python 3.9+ not found.
:end
echo.
pause
