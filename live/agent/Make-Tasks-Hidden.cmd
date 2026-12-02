@echo off
title GlowOps — make check-ins hidden
cd /d "%~dp0"
net session >nul 2>&1
if errorlevel 1 (
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Register-GlowOpsTasks.ps1" -InstallDir "C:\ProgramData\GlowOps"
if errorlevel 1 (
  echo.
  echo Could not register hidden tasks. Is GlowOpsAgent.exe installed under C:\ProgramData\GlowOps?
  pause
  exit /b 1
)
echo.
echo Done. GlowOpsHeartbeat and GlowOpsInventory now run hidden.
pause
exit /b 0
