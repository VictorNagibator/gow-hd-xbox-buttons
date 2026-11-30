@echo off
rem Builds dist\GoW-Xbox-Buttons.exe (one file, no Python needed to run it).
rem Needs Python 3.8+; installs PyInstaller and Pillow into the current Python.
setlocal
cd /d "%~dp0"
py -3 -m pip install --upgrade pyinstaller -r requirements.txt || exit /b 1
py -3 tools\make_assets.py || exit /b 1
py -3 -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name GoW-Xbox-Buttons --icon assets\icon.ico ^
    --paths src --add-data "assets;assets" src\main.py || exit /b 1
echo.
echo Built: dist\GoW-Xbox-Buttons.exe
