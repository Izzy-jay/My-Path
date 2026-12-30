@echo off
cd /d "%~dp0"
where pyw >nul 2>nul
if not errorlevel 1 (
  start "" pyw -3 launch.pyw %*
  exit /b
)
where pythonw >nul 2>nul
if not errorlevel 1 (
  start "" pythonw launch.pyw %*
  exit /b
)
where uv >nul 2>nul
if not errorlevel 1 (
  powershell -NoProfile -WindowStyle Hidden -Command "$growthUv=(Get-Command uv.exe -ErrorAction Stop).Source; $growthArgs=@('run','--no-project','--python','3.12','--with-requirements','requirements.txt','pythonw','launch.pyw'); Start-Process -FilePath $growthUv -ArgumentList $growthArgs -WorkingDirectory '%CD%' -WindowStyle Hidden"
  exit /b
)
echo Install Python 3.10 or newer with the Windows launcher.
pause
