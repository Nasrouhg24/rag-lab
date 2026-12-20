@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install-DesktopShortcuts.ps1"
if errorlevel 1 (
  echo Shortcut installation failed. Keep this window open and share the error.
  pause
)
