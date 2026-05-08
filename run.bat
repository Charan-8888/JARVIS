@echo off
:: ════════════════════════════════════════════════════════════
::  JARVIS – Run Script  (Fixed – Error 5)
::  Root cause: was missing "cd to script dir" so venv lookup
::  failed when run from a different directory. Also, the em-dash
::  (–) copied from documents is NOT the same as --.
::  Fix: cd to script dir first, use %* passthrough for args.
:: ════════════════════════════════════════════════════════════

title JARVIS – AI Voice Assistant
color 0B

:: ── Step 1: Always cd to the directory containing run.bat ──
cd /d "%~dp0"

:: ── Step 2: Activate virtualenv ────────────────────────────
if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
) else (
    echo.
    echo  [ERROR] Virtual environment not found.
    echo  Run install.bat first to set up JARVIS.
    echo.
    pause
    exit /b 1
)

:: ── Step 3: Check Python is available ──────────────────────
python --version >nul 2>&1
if errorlevel 1 (
    echo.
    echo  [ERROR] Python not found in venv. Re-run install.bat.
    echo.
    pause
    exit /b 1
)

:: ── Step 4: Auto-start Ollama if not running ───────────────
ollama list >nul 2>&1
if errorlevel 1 (
    echo  Starting Ollama in background...
    start /min "" ollama serve
    timeout /t 3 /nobreak >nul
)

:: ── Step 5: Parse mode argument ────────────────────────────
::
::  Usage:
::    run.bat              → voice mode  (default)
::    run.bat --text       → text / REPL mode
::    run.bat --gui        → PyQt5 GUI dashboard
::    run.bat --agent      → autonomous agent mode
::
::  NOTE: use double-hyphen "--" not em-dash "–"
::        If copied from a document, retype the hyphens manually.
::

set MODE=voice
set EXTRA_ARGS=

:parse_args
if /i "%~1"=="--gui"   ( set MODE=gui   & shift & goto parse_args )
if /i "%~1"=="--text"  ( set MODE=text  & shift & goto parse_args )
if /i "%~1"=="--agent" ( set MODE=agent & shift & goto parse_args )
if /i "%~1"=="-gui"    ( set MODE=gui   & shift & goto parse_args )
if /i "%~1"=="-text"   ( set MODE=text  & shift & goto parse_args )
if /i "%~1"=="-agent"  ( set MODE=agent & shift & goto parse_args )
:: Accept plain words too (run.bat text / run.bat gui)
if /i "%~1"=="gui"     ( set MODE=gui   & shift & goto parse_args )
if /i "%~1"=="text"    ( set MODE=text  & shift & goto parse_args )
if /i "%~1"=="agent"   ( set MODE=agent & shift & goto parse_args )
:: Collect any remaining flags into EXTRA_ARGS (e.g. --debug)
if not "%~1"=="" (
    set EXTRA_ARGS=%EXTRA_ARGS% %~1
    shift
    goto parse_args
)

:: ── Step 6: Launch ─────────────────────────────────────────
echo.
if "%MODE%"=="gui" (
    echo  Launching JARVIS GUI Dashboard...
    echo.
    python main.py --gui %EXTRA_ARGS%
) else if "%MODE%"=="text" (
    echo  Launching JARVIS in text mode...
    echo  Type your commands below. Press Ctrl+C to exit.
    echo.
    python main.py --text %EXTRA_ARGS%
) else if "%MODE%"=="agent" (
    echo  Launching JARVIS Autonomous Agent Mode...
    echo.
    python main.py --agent %EXTRA_ARGS%
) else (
    echo  Launching JARVIS in voice mode...
    echo  Say "Hey Jarvis" to activate.
    echo.
    python main.py %EXTRA_ARGS%
)

:: ── Step 7: Keep window open on crash ──────────────────────
if errorlevel 1 (
    echo.
    echo  [ERROR] JARVIS exited with an error (code %errorlevel%).
    echo  Check the output above for details.
    echo.
    pause
)
