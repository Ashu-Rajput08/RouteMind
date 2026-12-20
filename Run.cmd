@echo off
setlocal
powershell.exe -NoProfile -File "%~dp0tools\local.ps1" %*
if errorlevel 1 (
    echo RouteMind could not complete the command. Check the message above.
    pause
    exit /b 1
)
