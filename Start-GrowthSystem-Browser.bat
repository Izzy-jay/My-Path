@echo off
cd /d "%~dp0"
echo Starting My Path in your browser.
echo Keep this window open while using the app. Close it when finished.
if exist ".venv\Scripts\python.exe" goto run_venv
where python >nul 2>&1
if not errorlevel 1 goto run_python
where py >nul 2>&1
if not errorlevel 1 goto run_py
echo Python 3.10 or newer is required to run this source copy.
pause
exit /b 1
:run_venv
".venv\Scripts\python.exe" web_app.py --browser
goto finished
:run_python
python web_app.py --browser
goto finished
:run_py
py -3 web_app.py --browser
:finished
echo My Path stopped.
pause