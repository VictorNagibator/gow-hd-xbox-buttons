@echo off
rem Starts the installer from source. Needs Python 3.8+ (python.org) with Tk, which the
rem standard Windows installer includes. Pillow is installed automatically on first run.
setlocal
cd /d "%~dp0"

set PY=
where py >nul 2>nul && set PY=py -3
if not defined PY where python >nul 2>nul && set PY=python
if not defined PY (
    echo Python 3 was not found.
    echo Install it from https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^)
    echo or download the ready-made GoW-Xbox-Buttons.exe from the Releases page.
    pause
    exit /b 1
)

%PY% -c "import PIL" 2>nul || (
    echo Installing Pillow...
    %PY% -m pip install --user -r requirements.txt || (pause & exit /b 1)
)

%PY% src\main.py %*
if errorlevel 1 pause
