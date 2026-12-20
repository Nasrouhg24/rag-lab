@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install-Postgres-Shortcuts.ps1"
if errorlevel 1 (
  echo PostgreSQL shortcut installation failed. Keep this window open and share the error.
  pause
)
