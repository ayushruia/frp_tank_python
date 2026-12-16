@echo off
rem Build the Windows executable for tankdesigner.
rem Requires Python 3.10+ ("py" launcher) on Windows.
setlocal
cd /d "%~dp0.."

if not exist .venv-win (
  py -3 -m venv .venv-win || goto :error
)
call .venv-win\Scripts\activate.bat || goto :error
python -m pip install --upgrade pip || goto :error
pip install -e ".[web,packaging]" || goto :error

pyinstaller packaging\tankdesigner.spec --noconfirm --clean || goto :error

echo.
echo Build complete: dist\tankdesigner.exe
echo Double-click "packaging\Start Tank Designer.bat" to launch the web UI.
exit /b 0

:error
echo.
echo Build failed.
exit /b 1
