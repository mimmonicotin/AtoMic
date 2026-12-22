@echo off
title AtoMic - 1-Click Installer
cd /d "%~dp0"
echo ============================================
echo   AtoMic - Lightweight Desktop AI Copilot
echo ============================================
echo.
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python 3.10+ not found in PATH.
    echo Download Python from https://www.python.org/downloads/ and check "Add Python to PATH".
    pause
    exit /b 1
)
echo Installing lightweight dependencies into .\libs ...
python -m pip install --upgrade --target "%~dp0libs" -r "%~dp0requirements.txt"
if errorlevel 1 (
    echo [ERROR] Installation failed. Check your internet connection and try again.
    pause
    exit /b 1
)
echo.
echo [OK] AtoMic is ready! Double-click Launch_AtoMic.cmd to start.
pause
