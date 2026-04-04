@echo off
title GOG Texture Extractor - Build EXE
echo.
echo  ============================================
echo   GOG Texture Extractor - Build Tool
echo  ============================================
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo  [ERROR] Python not found. Please install Python 3.8+ from python.org
    echo          Make sure to check "Add Python to PATH" during installation.
    pause
    exit /b 1
)
echo  [OK] Python found.

pip show pyinstaller >nul 2>&1
if errorlevel 1 (
    echo  [..] Installing PyInstaller...
    pip install pyinstaller
)
echo  [OK] PyInstaller ready.

echo.
echo  [..] Building GOG_Texture_Extractor.exe ...
echo.

pyinstaller --onefile --windowed --name "GOG_Texture_Extractor" --icon "app_icon.ico" --add-data "app_icon.ico;." gog_extractor.py

if errorlevel 1 (
    echo.
    echo  [ERROR] Build failed. See output above for details.
    pause
    exit /b 1
)

echo.
echo  ============================================
echo   SUCCESS!
echo   Your EXE is in the "dist" folder.
echo  ============================================
echo.
pause
