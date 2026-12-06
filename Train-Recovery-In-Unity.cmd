@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\train-hover.ps1" -Task RecoveryV4 -InEditor
if errorlevel 1 pause
