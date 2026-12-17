@echo off
setlocal
cd /d "%~dp0"
py -3 -m pip install --upgrade pip -r requirements.txt pyinstaller
if errorlevel 1 exit /b 1
py -3 -m PyInstaller --noconfirm --clean --onefile --windowed --name AutoTellyBridge --collect-submodules core app.py
if errorlevel 1 exit /b 1
echo Built: %CD%\dist\AutoTellyBridge.exe
