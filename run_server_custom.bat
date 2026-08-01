@echo off
REM Minecraft Realm Map Server - Custom World Version
REM Use this to specify a custom world path

cls
echo.
echo ========================================
echo   Minecraft Realm Map Server
echo   (Custom World Path)
echo ========================================
echo.

cd /d "%~dp0"

REM Ask for world path
set /p WORLD_PATH="Enter path to your Minecraft world: "

if not exist "%WORLD_PATH%\region" (
    echo.
    echo ERROR: Could not find 'region' folder in:
    echo %WORLD_PATH%
    echo.
    echo Make sure your path is correct and contains a 'region' folder.
    pause
    exit /b 1
)

echo.
echo Setting world path to: %WORLD_PATH%
echo Starting server...
echo.
echo 📍 Open your browser to: http://localhost:5000
echo 🔄 Map will auto-update when you build
echo.
echo Press CTRL+C to stop the server
echo.
echo ========================================
echo.

REM Set environment variable and run server
set MINECRAFT_WORLD_PATH=%WORLD_PATH%
.\.venv\Scripts\python.exe main.py

pause
