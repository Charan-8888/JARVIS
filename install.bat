@echo off
title JARVIS Setup
color 0A

echo.
echo  ======================================================
echo   JARVIS – Fully Local AI Voice Assistant
echo   Setup Script
echo  ======================================================
echo.

:: ── Check Python ──────────────────────────────────────────
echo [1/6] Checking Python...
python --version >nul 2>&1
if errorlevel 1 (
    echo  ERROR: Python not found. Please install Python 3.10 or 3.11.
    echo  Download: https://www.python.org/downloads/
    pause
    exit /b 1
)
python --version
echo  OK

:: ── Check Ollama ──────────────────────────────────────────
echo.
echo [2/6] Checking Ollama...
ollama --version >nul 2>&1
if errorlevel 1 (
    echo  WARNING: Ollama not found.
    echo  Please install Ollama from: https://ollama.com/download
    echo  Then run: ollama pull qwen2.5
    echo  Continuing setup...
) else (
    ollama --version
    echo  OK
)

:: ── Check FFmpeg ──────────────────────────────────────────
echo.
echo [3/6] Checking FFmpeg...
ffmpeg -version >nul 2>&1
if errorlevel 1 (
    echo  WARNING: FFmpeg not found.
    echo  Whisper requires FFmpeg. Install via:
    echo    winget install Gyan.FFmpeg
    echo  or download from: https://ffmpeg.org/download.html
    echo  Continuing setup...
) else (
    echo  FFmpeg found. OK
)

:: ── Create virtual environment ────────────────────────────
echo.
echo [4/6] Creating Python virtual environment...
if not exist "venv" (
    python -m venv venv
    echo  Virtual environment created.
) else (
    echo  Virtual environment already exists.
)

:: ── Activate and install packages ─────────────────────────
echo.
echo [5/6] Installing Python packages...
call venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 (
    echo  ERROR: Package installation failed. Check errors above.
    pause
    exit /b 1
)
echo  Packages installed. OK

:: ── Copy .env if not exists ───────────────────────────────
echo.
echo [6/6] Setting up configuration...
if not exist ".env" (
    copy .env.example .env
    echo  Created .env from template. Please edit .env to configure JARVIS.
) else (
    echo  .env already exists. Skipping.
)

:: ── Create directories ────────────────────────────────────
if not exist "logs" mkdir logs
if not exist "data\chroma_db" mkdir data\chroma_db
if not exist "models" mkdir models

echo.
echo  ======================================================
echo   Setup Complete!
echo  ======================================================
echo.
echo  Next steps:
echo    1. Edit .env to configure your preferences
echo    2. Make sure Ollama is running: ollama serve
echo    3. Pull AI model: ollama pull qwen2.5
echo    4. Run JARVIS: python main.py
echo.
pause
