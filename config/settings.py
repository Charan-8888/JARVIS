"""
JARVIS – Central Configuration
Loads settings from .env with sensible defaults.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# ── Load .env ─────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _bool(val: str, default: bool = True) -> bool:
    return str(val).lower() in ("1", "true", "yes") if val else default


def _int(val: str, default: int = 0) -> int:
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


# ── AI / LLM ──────────────────────────────────────────────
MODEL: str = os.getenv("JARVIS_MODEL", "qwen2.5")
FALLBACK_MODEL: str = os.getenv("JARVIS_FALLBACK_MODEL", "llama3")
OLLAMA_HOST: str = os.getenv("OLLAMA_HOST", "http://localhost:11434")

# ── Speech Recognition ────────────────────────────────────
WHISPER_MODEL: str = os.getenv("WHISPER_MODEL", "medium")

# ── Wake Word ─────────────────────────────────────────────
PICOVOICE_KEY: str = os.getenv("PICOVOICE_ACCESS_KEY", "")
WAKE_WORD: str = os.getenv("WAKE_WORD", "hey jarvis")

# ── TTS ───────────────────────────────────────────────────
TTS_ENGINE: str = os.getenv("TTS_ENGINE", "pyttsx3")   # pyttsx3 | edge-tts | coqui
TTS_VOICE_RATE: int = _int(os.getenv("TTS_VOICE_RATE"), 175)
TTS_VOICE_INDEX: int = _int(os.getenv("TTS_VOICE_INDEX"), 0)
EDGE_TTS_VOICE: str = os.getenv("EDGE_TTS_VOICE", "en-US-GuyNeural")

# ── Memory ────────────────────────────────────────────────
SHORT_TERM_LIMIT: int = _int(os.getenv("SHORT_TERM_LIMIT"), 10)
CHROMA_DB_PATH: Path = BASE_DIR / os.getenv("CHROMA_DB_PATH", "data/chroma_db")
EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")

# ── Logging ───────────────────────────────────────────────
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO").upper()
LOG_DIR: Path = BASE_DIR / os.getenv("LOG_DIR", "logs")

# ── Security ──────────────────────────────────────────────
CONFIRM_DANGEROUS: bool = _bool(os.getenv("CONFIRM_DANGEROUS"), True)

# PERMISSION_MODE: normal | strict | relaxed | off
PERMISSION_MODE: str = os.getenv("PERMISSION_MODE", "normal").lower()

# ── Paths ─────────────────────────────────────────────────
MODELS_DIR: Path = BASE_DIR / "models"
DATA_DIR: Path = BASE_DIR / "data"

# Ensure critical directories exist
LOG_DIR.mkdir(parents=True, exist_ok=True)
CHROMA_DB_PATH.mkdir(parents=True, exist_ok=True)
DATA_DIR.mkdir(parents=True, exist_ok=True)
MODELS_DIR.mkdir(parents=True, exist_ok=True)

# ── LoRA / Fine-tuned Model ───────────────────────────────
_raw_lora_path = os.getenv("LORA_PATH", "").strip()
LORA_PATH: str          = _raw_lora_path
LORA_BASE_MODEL: str    = os.getenv("LORA_BASE_MODEL", "Qwen/Qwen2.5-1.5B-Instruct")
LORA_MODE: str          = os.getenv("LORA_MODE", "disabled").lower()   # hybrid|standalone|disabled
LORA_4BIT: bool         = _bool(os.getenv("LORA_4BIT"), True)
LORA_DIR: Path          = BASE_DIR / "lora"
LORA_DIR.mkdir(exist_ok=True)

# Resolve LORA_PATH relative to project root if it is not absolute
if LORA_PATH and not Path(LORA_PATH).is_absolute():
    LORA_PATH = str(BASE_DIR / LORA_PATH)
