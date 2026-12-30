@echo off
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
  py -3 launch.py --desktop
  goto finished
)
where uv >nul 2>nul
if not errorlevel 1 (
  uv run --no-project --python 3.12 python launch.py --desktop
  goto finished
)
where python >nul 2>nul
if not errorlevel 1 (
  python launch.py --desktop
  goto finished
)
echo Install Python 3.10 or newer with Tkinter, then run this file again.
pause
exit /b 1
:finished
if errorlevel 1 pause

