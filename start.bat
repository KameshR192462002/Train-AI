@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

title RailReserve AI

if not exist ".venv\Scripts\python.exe" (
    echo [Setup] Creating Python virtual environment...
    set "PY_CMD=python"
    python --version >nul 2>&1
    if errorlevel 1 (
        if exist "%LOCALAPPDATA%\Programs\Python\Python314\python.exe" (
            set "PY_CMD=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
        )
    )
    "!PY_CMD!" -m venv .venv
    if errorlevel 1 (
        echo [Error] Could not create virtual environment. Ensure Python is installed.
        pause
        exit /b 1
    )
    echo [Setup] Installing dependencies from requirements.txt...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [Error] Dependency installation failed.
        pause
        exit /b 1
    )
)

echo Starting RailReserve AI...
start "" /b cmd /c "ping -n 4 127.0.0.1 >nul & start http://127.0.0.1:5000"
".venv\Scripts\python.exe" app.py

echo.
echo Server stopped.
pause
