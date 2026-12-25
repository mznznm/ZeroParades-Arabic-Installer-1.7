@echo off
chcp 65001 >nul 2>nul
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -STA -File "%~dp0installer\Install.ps1" -Check %*
if errorlevel 1 (
  echo.
  echo The program reported an error - see the message window or ArabicPatch_Backup\installer_log.txt
  pause
)
