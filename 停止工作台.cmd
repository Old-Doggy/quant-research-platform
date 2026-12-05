@echo off
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start_workbench.ps1" -Stop %*
echo.
pause
endlocal
