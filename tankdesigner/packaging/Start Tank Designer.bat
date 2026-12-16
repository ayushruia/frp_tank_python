@echo off
rem Launch the tankdesigner web UI and open it in the default browser.
setlocal
set "EXE=%~dp0..\dist\tankdesigner.exe"
if not exist "%EXE%" set "EXE=tankdesigner.exe"

start "Tank Designer" "%EXE%" web
timeout /t 3 /nobreak >nul
start "" "http://127.0.0.1:8000"
endlocal
