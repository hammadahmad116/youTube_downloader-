@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

REM ── Create venv if missing ──────────────────────────────────────────────
if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    py -3 -m venv .venv 2>nul || python -m venv .venv
    if not exist ".venv\Scripts\python.exe" (
        echo ERROR: Could not create virtual environment.
        echo Make sure Python 3 is installed: https://www.python.org/downloads/
        pause
        exit /b 1
    )
    echo Installing dependencies...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet
)

REM ── Check if yt-dlp needs updating (optional, silent) ───────────────────
".venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet 2>nul

REM ── Launch ──────────────────────────────────────────────────────────────
".venv\Scripts\python.exe" youtube_downloader.py %*
endlocal
