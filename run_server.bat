@echo off
REM Minecraft Realm Map Server - Startup Script
REM This script starts the map server with auto-detected world

cls
echo.
echo ========================================
echo   Minecraft Realm Map Server
echo ========================================
echo.

cd /d "%~dp0"

echo Activating Python environment...
if not exist ".venv\Scripts\python.exe" (
    echo ERROR: Virtual environment not found!
    echo Please run: python -m venv .venv
    pause
    exit /b 1
)

echo.
echo Starting server...
echo.
echo 📍 Open your browser to: http://localhost:5000
echo 🔄 Map will auto-update when you build
echo.
echo Press CTRL+C to stop the server
echo.
echo ========================================
echo.

REM Run the server with auto-detected world
.\.venv\Scripts\python.exe main.py

pause
