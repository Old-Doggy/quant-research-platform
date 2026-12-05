@echo off
setlocal
cd /d "%~dp0"
echo Starting quant workbench...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start_workbench.ps1" %*
if errorlevel 1 (
  echo.
  echo Launch failed or the server exited with an error. See messages above.
  pause
)
endlocal
