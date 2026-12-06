@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\train-hover.ps1"
if errorlevel 1 pause
