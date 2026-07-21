@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0sync-skills.ps1" %*
