@echo off
setlocal
cd /d "%~dp0"
where uv >nul 2>nul
if errorlevel 1 (
  echo Install uv or Python 3.10+ to build GrowthSystem.exe.
  pause
  exit /b 1
)
echo Building the standalone desktop app. This can take a few minutes.
uv run --no-project --python 3.12 --with-requirements requirements.txt --with pyinstaller python -m PyInstaller --noconfirm --clean --onefile --noconsole --name GrowthSystem --icon "%CD%\web\icon.ico" --distpath . --workpath build --specpath build --add-data "%CD%\web;web" --add-data "%CD%\native_dialog.py;." --collect-all webview --collect-all pypdf --hidden-import webview.platforms.edgechromium web_app.py
if errorlevel 1 (
  echo Build failed. Review the output above and try again.
  pause
  exit /b 1
)
echo Created GrowthSystem.exe beside this file.
pause
