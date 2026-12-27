@echo off
chcp 65001 >nul
cd /d "%~dp0"
py -m pip install --upgrade pyinstaller
py -m PyInstaller --noconfirm --clean --windowed --contents-directory . --name "ARSACIA_ADMIN_DESK" --add-data "data;data" --add-data "assets;assets" main.py
if errorlevel 1 (
  echo Build failed.
  pause
  exit /b 1
)
echo.
echo Build completed. EXE: dist\ARSACIA_ADMIN_DESK\ARSACIA_ADMIN_DESK.exe
pause
