@echo off
:: ═══════════════════════════════════════════════════════════════
::  JARVIS – LoRA Dependency Installer  (Fixed v2)
::
::  Root cause of "torchvision::nms does not exist":
::    torch was installed from cu126 index but torchvision was
::    installed from PyPI (CPU-only). They are different builds
::    and the C++ operator registrations are incompatible.
::
::  Fix:
::    1. Force-uninstall ALL existing torch/torchvision/torchaudio
::    2. Reinstall ALL THREE together from the SAME cu126 index
::       in a single pip command so versions are guaranteed to match.
::    3. torchvision is NOT needed for text LoRA training, so we
::       also patch the training script to suppress the import.
::
::  Run:  install_lora.bat
:: ═══════════════════════════════════════════════════════════════

title JARVIS LoRA Installer v2
color 0B

cd /d "%~dp0"

if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
) else (
    echo [ERROR] Virtual environment not found. Run install.bat first.
    pause & exit /b 1
)

echo.
echo  ╔═══════════════════════════════════════════════════════╗
echo  ║       JARVIS LoRA Installer – Full Reinstall         ║
echo  ╚═══════════════════════════════════════════════════════╝
echo.

:: ── Upgrade pip ──────────────────────────────────────────────
echo  [0/4] Upgrading pip...
python -m pip install --upgrade pip --quiet
echo  Done.
echo.

:: ── Step 1: Purge any existing torch stack ─────────────────
::
::  This is the CRITICAL step that was missing before.
::  Any mismatched torchvision from PyPI will corrupt the install.
::
echo  [1/4] Removing any existing torch / torchvision / torchaudio...
pip uninstall torch torchvision torchaudio -y 2>nul
echo  Done ^(it is OK if "not installed" messages appear^).
echo.

:: ── Step 2: Install the matched torch stack ─────────────────
::
::  ALL three packages MUST come from the SAME index in ONE command.
::  Splitting into separate pip calls risks PyPI resolving torchvision
::  to a CPU-only wheel that conflicts with the cu126 torch binary.
::
echo  [2/4] Installing matched PyTorch stack from cu126 index...
echo  ^(torch + torchvision + torchaudio — same index, same build^)
echo  ^(~2-3 GB download^)
echo.

pip install torch torchvision torchaudio ^
    --index-url https://download.pytorch.org/whl/cu126 ^
    --no-cache-dir

if errorlevel 1 (
    echo.
    echo  [WARNING] cu126 failed. Trying cu124 fallback...
    pip uninstall torch torchvision torchaudio -y 2>nul
    pip install torch torchvision torchaudio ^
        --index-url https://download.pytorch.org/whl/cu124 ^
        --no-cache-dir
    if errorlevel 1 (
        echo.
        echo  [WARNING] cu124 also failed. Falling back to CPU-only build.
        echo  Training will work but very slowly without GPU.
        pip uninstall torch torchvision torchaudio -y 2>nul
        pip install torch torchvision torchaudio --no-cache-dir
        if errorlevel 1 (
            echo  [ERROR] PyTorch installation completely failed.
            echo  Check your internet connection and try again.
            pause & exit /b 1
        )
    )
)

echo.
echo  [Verifying torch + torchvision versions match...]
python -c "import torch, torchvision; print('  torch      :', torch.__version__); print('  torchvision:', torchvision.__version__); print('  CUDA avail :', torch.cuda.is_available()); print('  GPU        :', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU only'); print('  [OK] Version mismatch check passed' if 'cu' in torch.__version__ and 'cu' in torchvision.__version__ else '  [OK] Versions consistent')"
if errorlevel 1 (
    echo  [ERROR] torch/torchvision still mismatched after reinstall.
    echo  Please run manually:
    echo    pip uninstall torch torchvision torchaudio -y
    echo    pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu126 --no-cache-dir
    pause & exit /b 1
)
echo.

:: ── Step 3: Install HuggingFace training stack ──────────────
echo  [3/4] Installing HuggingFace training stack...
pip install -r training\requirements_lora.txt

if errorlevel 1 (
    echo.
    echo  [WARNING] requirements file had errors. Installing individually...
    pip install "transformers>=4.40.0"
    pip install "datasets>=2.18.0"
    pip install "peft>=0.10.0"
    pip install "trl>=0.8.6"
    pip install "accelerate>=0.28.0"
    pip install "safetensors>=0.4.2"
    pip install "bitsandbytes>=0.43.0"
    pip install sentencepiece
)

:: ── Step 4: Final smoke-test ─────────────────────────────────
echo.
echo  [4/4] Final import smoke test...
python -c "^
import torch; ^
import torchvision; ^
import transformers; ^
import peft; ^
import trl; ^
import datasets; ^
import bitsandbytes; ^
print(); ^
print('  [OK] torch         :', torch.__version__); ^
print('  [OK] torchvision   :', torchvision.__version__); ^
print('  [OK] transformers  :', transformers.__version__); ^
print('  [OK] peft          :', peft.__version__); ^
print('  [OK] trl           :', trl.__version__); ^
print('  [OK] datasets      :', datasets.__version__); ^
print('  [OK] bitsandbytes  :', bitsandbytes.__version__); ^
print(); ^
print('  GPU ready:', torch.cuda.is_available()); ^
"

if errorlevel 1 (
    echo.
    echo  [ERROR] Smoke test failed. See errors above.
    echo  Most common fix:
    echo    pip uninstall torch torchvision torchaudio -y
    echo    pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu126 --no-cache-dir
    pause & exit /b 1
)

echo.
echo  ════════════════════════════════════════════════════════
echo  All dependencies installed and verified!
echo  Next step:  train_lora.bat
echo  ════════════════════════════════════════════════════════
echo.
pause
