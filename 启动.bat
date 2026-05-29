@echo off
title DocProcessor

python --version >nul 2>&1
if errorlevel 1 (
    echo Python not found
    pause
    exit /b 1
)

:: API Key is configured in config.py

echo.
echo   http://127.0.0.1:8000
echo.

cd /d "%~dp0"
python run.py
pause