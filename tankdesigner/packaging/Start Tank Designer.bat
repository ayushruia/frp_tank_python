@echo off
rem Launch the tankdesigner web UI and open it in the default browser.
setlocal
set "EXE=%~dp0tankdesigner.exe"
if not exist "%EXE%" set "EXE=%~dp0..\dist\tankdesigner.exe"
if not exist "%EXE%" set "EXE=tankdesigner.exe"

"%EXE%" web --open
endlocal
