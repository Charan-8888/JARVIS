@echo off
:: ═══════════════════════════════════════════════════════════════
::  JARVIS – LoRA Training Quick-Start
::  Runs all three pipeline steps in sequence.
::
::  Usage:
::    train_lora.bat                  ← generate data + train + test
::    train_lora.bat --samples 5000   ← custom dataset size
::    train_lora.bat --skip-generate  ← skip dataset generation (reuse existing)
::    train_lora.bat --compare        ← show base vs LoRA comparison in test
:: ═══════════════════════════════════════════════════════════════

title JARVIS LoRA Training Pipeline
color 0D

:: Always run from the script's directory
cd /d "%~dp0"

:: ── Activate venv ─────────────────────────────────────────────
if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
) else (
    echo [ERROR] Virtual environment not found. Run install.bat first.
    pause & exit /b 1
)

:: ── Parse flags ───────────────────────────────────────────────
set SKIP_GENERATE=0
set SAMPLES=4000
set COMPARE=
set EXTRA=

:parse
if /i "%~1"=="--skip-generate" ( set SKIP_GENERATE=1 & shift & goto parse )
if /i "%~1"=="--compare"       ( set COMPARE=--compare & shift & goto parse )
if /i "%~1"=="--samples"       ( set SAMPLES=%~2 & shift & shift & goto parse )
if not "%~1"==""               ( set EXTRA=%EXTRA% %~1 & shift & goto parse )

echo.
echo  ╔═══════════════════════════════════════════════════════╗
echo  ║       JARVIS LoRA Training Pipeline                  ║
echo  ║       RTX 3050 Optimised   ·   QLoRA 4-bit           ║
echo  ╚═══════════════════════════════════════════════════════╝
echo.

:: ── Step 1: Generate dataset ──────────────────────────────────
if "%SKIP_GENERATE%"=="0" (
    echo  [1/3] Generating training dataset ^(%SAMPLES% samples^)...
    echo.
    python dataset\generate_dataset.py --samples %SAMPLES%
    if errorlevel 1 (
        echo  [ERROR] Dataset generation failed.
        pause & exit /b 1
    )
    echo.
    echo  [OK] Dataset generated.
) else (
    echo  [1/3] Skipping dataset generation ^(--skip-generate^).
)
echo.

:: ── Step 2: Train ─────────────────────────────────────────────
echo  [2/3] Starting LoRA training...
echo  ^(This may take 30-90 minutes on RTX 3050^)
echo.
python training\train_lora.py %EXTRA%
if errorlevel 1 (
    echo  [ERROR] Training failed. Check output above.
    pause & exit /b 1
)
echo.
echo  [OK] Training complete.
echo.

:: ── Step 3: Test ──────────────────────────────────────────────
echo  [3/3] Running test suite...
echo.
python training\test_model.py %COMPARE%
if errorlevel 1 (
    echo  [WARNING] Test script encountered an error.
)
echo.

:: ── Done ──────────────────────────────────────────────────────
echo  ════════════════════════════════════════════════════════
echo  LoRA pipeline complete!
echo  Adapter saved in: lora\
echo  To use with JARVIS: set LORA_PATH in .env
echo  ════════════════════════════════════════════════════════
echo.
pause
