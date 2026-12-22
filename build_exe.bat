@echo off
title AtoMic - Portable EXE Builder
cd /d "%~dp0"
echo Building portable AtoMic.exe via PyInstaller...
python -m pip install pyinstaller --quiet
python -m PyInstaller --noconfirm --onefile --windowed --name AtoMic --paths libs --hidden-import viva_client --hidden-import doc_rag --hidden-import atomic_skills --hidden-import skill_security --hidden-import author_security --hidden-import live_translator --hidden-import episodic_memory --hidden-import continuity --hidden-import tool_router --hidden-import win_ocr --hidden-import super_tools --add-data "plugins;plugins" --add-data "ui_island.html;." atomic.py
if errorlevel 1 (
    echo [ERROR] Build failed.
    pause
    exit /b 1
)
echo.
echo [OK] Portable executable ready at: dist\AtoMic.exe
pause
