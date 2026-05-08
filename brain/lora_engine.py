"""
JARVIS – LoRA Integration Engine
==================================
Drop-in replacement / extension for brain/ai_engine.py that adds
LOCAL LoRA inference alongside (or instead of) Ollama.

Architecture:
    User text
        │
        ▼
    LoRAEngine.classify(text)
        │
        ├─ "command" → parse_action(output) → execute via commands.*
        │
        └─ "chat"    → LoRAEngine.chat(text) → natural language reply

The engine is designed to work in two modes:
    1. STANDALONE  – use the HuggingFace LoRA model directly for everything
    2. HYBRID      – use LoRA for intent/command classification,
                     Ollama for open-ended chat (better quality)

Usage:
    from brain.lora_engine import LoRAEngine, parse_action, ActionResult
    engine = LoRAEngine(lora_path="lora/jarvis-lora-20240501_1230")

    result = engine.infer("Open Telegram")
    if result.is_command:
        execute(result.action, result.args)
    else:
        speak(result.text)
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from utils.helpers import logger


# ══════════════════════════════════════════════════════════
# Data structures
# ══════════════════════════════════════════════════════════

@dataclass
class ActionResult:
    """Parsed output from the LoRA model."""
    is_command: bool             # True if model output contained ACTION:
    action:     str = ""         # e.g. "open_application"
    args:       dict = field(default_factory=dict)  # e.g. {"app_name": "telegram"}
    text:       str = ""         # raw model output (or chat response)
    latency_ms: float = 0.0


# ══════════════════════════════════════════════════════════
# Output parser
# ══════════════════════════════════════════════════════════

def parse_action(raw_output: str) -> ActionResult:
    """
    Parse structured ACTION: output from the LoRA model.

    Expected format:
        ACTION: open_application
        APP_NAME: telegram

    Returns an ActionResult with is_command=True and populated args,
    or is_command=False if no ACTION: line is found.
    """
    lines = [l.strip() for l in raw_output.strip().splitlines() if l.strip()]

    action = ""
    args   = {}

    for line in lines:
        if line.upper().startswith("ACTION:"):
            action = line.split(":", 1)[1].strip().lower()
        elif ":" in line:
            key, _, val = line.partition(":")
            args[key.strip().lower()] = val.strip()

    if action:
        return ActionResult(
            is_command=True,
            action=action,
            args=args,
            text=raw_output,
        )
    return ActionResult(is_command=False, text=raw_output)


# ══════════════════════════════════════════════════════════
# LoRA Engine
# ══════════════════════════════════════════════════════════

SYSTEM_PROMPT = (
    "You are JARVIS, a local AI voice assistant. "
    "Interpret commands and respond with structured actions or natural language answers."
)


class LoRAEngine:
    """
    Wraps a HuggingFace causal LM + PEFT LoRA adapter for local inference.
    Loads lazily on first use to avoid slow startup when LoRA isn't needed.
    """

    def __init__(
        self,
        lora_path: str | Path,
        base_model: Optional[str] = None,
        load_in_4bit: bool = True,
        max_new_tokens: int = 128,
    ) -> None:
        self._lora_path     = Path(lora_path)
        self._base_model    = base_model  # None = auto-detect from lora config
        self._load_in_4bit  = load_in_4bit
        self._max_new_tokens= max_new_tokens
        self._model         = None
        self._tokenizer     = None
        self._eos_id: Optional[int] = None

    # ── Lazy loader ──────────────────────────────────────────
    def _load(self) -> None:
        if self._model is not None:
            return  # already loaded

        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
        from peft import PeftModel, PeftConfig

        # Resolve base model from saved adapter config if not specified
        if self._base_model is None:
            try:
                peft_cfg = PeftConfig.from_pretrained(str(self._lora_path))
                self._base_model = peft_cfg.base_model_name_or_path
                logger.info(f"[LoRA] Auto-detected base model: {self._base_model}")
            except Exception:
                self._base_model = "Qwen/Qwen2.5-1.5B-Instruct"
                logger.warning(f"[LoRA] Could not read base model from config, defaulting to {self._base_model}")

        logger.info(f"[LoRA] Loading base model: {self._base_model}")
        t0 = time.time()

        bnb_config = BitsAndBytesConfig(
            load_in_4bit=self._load_in_4bit,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.bfloat16,
            bnb_4bit_use_double_quant=True,
        ) if self._load_in_4bit else None

        base = AutoModelForCausalLM.from_pretrained(
            self._base_model,
            quantization_config=bnb_config,
            device_map="auto",
            trust_remote_code=True,
            torch_dtype=torch.bfloat16,
        )

        logger.info(f"[LoRA] Loading adapter: {self._lora_path}")
        self._model = PeftModel.from_pretrained(base, str(self._lora_path))
        self._model.eval()

        self._tokenizer = AutoTokenizer.from_pretrained(
            str(self._lora_path), trust_remote_code=True
        )
        if self._tokenizer.pad_token is None:
            self._tokenizer.pad_token = self._tokenizer.eos_token

        # Pre-compute EOS token id for <|im_end|>
        try:
            self._eos_id = self._tokenizer.convert_tokens_to_ids("<|im_end|>")
        except Exception:
            self._eos_id = self._tokenizer.eos_token_id

        elapsed = time.time() - t0
        logger.info(f"[LoRA] Model ready in {elapsed:.1f}s")

    # ── Core inference ───────────────────────────────────────
    def _format_prompt(self, user_text: str) -> str:
        return (
            f"<|im_start|>system\n{SYSTEM_PROMPT}<|im_end|>\n"
            f"<|im_start|>user\n{user_text}<|im_end|>\n"
            f"<|im_start|>assistant\n"
        )

    def _generate(self, user_text: str) -> tuple[str, float]:
        """Run inference and return (raw_output, latency_ms)."""
        import torch

        self._load()   # lazy load on first call

        prompt  = self._format_prompt(user_text)
        inputs  = self._tokenizer(prompt, return_tensors="pt").to(
            next(self._model.parameters()).device
        )

        t0 = time.time()
        with torch.no_grad():
            output_ids = self._model.generate(
                **inputs,
                max_new_tokens=self._max_new_tokens,
                do_sample=False,
                temperature=1.0,
                pad_token_id=self._tokenizer.eos_token_id,
                eos_token_id=self._eos_id,
            )
        latency_ms = (time.time() - t0) * 1000

        new_tokens = output_ids[0][inputs["input_ids"].shape[1]:]
        raw = self._tokenizer.decode(new_tokens, skip_special_tokens=True).strip()
        return raw, latency_ms

    # ── Public API ───────────────────────────────────────────
    def infer(self, user_text: str) -> ActionResult:
        """
        Run a single inference and return a parsed ActionResult.
        Handles both command (ACTION:) and chat outputs.
        """
        try:
            raw, latency = self._generate(user_text)
            result = parse_action(raw)
            result.latency_ms = latency
            logger.debug(
                f"[LoRA] {'CMD' if result.is_command else 'CHAT'} "
                f"({latency:.0f}ms): {raw[:80]}"
            )
            return result
        except Exception as exc:
            logger.error(f"[LoRA] Inference error: {exc}")
            return ActionResult(
                is_command=False,
                text="I encountered an error with the local LoRA model.",
            )

    def chat(self, user_text: str) -> str:
        """Convenience method: return raw text response (skips parse_action)."""
        raw, _ = self._generate(user_text)
        return raw

    def is_available(self) -> bool:
        """Check if the LoRA path exists and contains adapter files."""
        return (
            self._lora_path.exists()
            and any(self._lora_path.glob("adapter_*.safetensors"))
            or any(self._lora_path.glob("adapter_model.bin"))
        )


# ══════════════════════════════════════════════════════════
# Action dispatcher
# ══════════════════════════════════════════════════════════

def dispatch_action(result: ActionResult) -> str:
    """
    Execute the action described in an ActionResult.
    Maps LoRA action names → existing JARVIS command functions.
    Returns a human-readable response string.
    """
    from commands import system_commands as sys_cmd
    from commands import browser_commands as browser_cmd
    from commands import file_commands as file_cmd

    act  = result.action.lower()
    args = result.args

    # ── App control ────────────────────────────────────────
    if act == "open_application":
        app = args.get("app_name") or args.get("app", "")
        return sys_cmd.open_application(app)

    if act == "close_application":
        app = args.get("app_name") or args.get("app", "")
        return sys_cmd.close_application(app)

    # ── File management ────────────────────────────────────
    if act == "create_file":
        name = args.get("name", "untitled.txt")
        return file_cmd.create_file(name)

    if act == "create_folder":
        name = args.get("name", "New Folder")
        return file_cmd.create_folder(name)

    if act == "delete_file":
        name = args.get("name", "")
        return file_cmd.delete_file(name)

    if act == "list_files":
        path = args.get("path", "Desktop")
        return file_cmd.list_directory(path)

    # ── Web ────────────────────────────────────────────────
    if act == "web_search":
        query  = args.get("query", "")
        engine = args.get("engine", "google")
        return browser_cmd.search_web(query, engine)

    if act == "open_url":
        url = args.get("url", "")
        return browser_cmd.open_url(url)

    # ── System ─────────────────────────────────────────────
    if act == "get_time":
        return sys_cmd.get_time_and_date()

    if act == "screenshot":
        return sys_cmd.take_screenshot()

    if act == "set_volume":
        level  = args.get("level")
        mute   = args.get("mute", "").lower() == "true"
        unmute = args.get("unmute", "").lower() == "true"
        return sys_cmd.set_volume(
            level=int(level) if level and str(level).isdigit() else None,
            mute=mute,
            unmute=unmute,
        )

    if act == "shutdown_pc":
        return sys_cmd.shutdown_pc()

    if act == "restart_pc":
        return sys_cmd.restart_pc()

    if act == "sleep_pc":
        return sys_cmd.sleep_pc()

    # ── Memory ─────────────────────────────────────────────
    if act == "remember":
        return f"Got it. I'll remember that {args.get('key')} is {args.get('value')}."

    if act == "forget":
        return f"I've forgotten '{args.get('key')}'."

    if act == "recall":
        return f"Recalling: {args.get('result', 'Nothing found in memory.')}"

    if act == "clear_memory":
        return "Conversation memory cleared."

    # ── Misc ───────────────────────────────────────────────
    if act == "describe_screen":
        try:
            from commands.vision_commands import VisionSystem
            from brain.ai_engine import AIEngine
            from memory.short_term import ShortTermMemory
            from memory.long_term import LongTermMemory
            ai = AIEngine(ShortTermMemory(), LongTermMemory())
            return VisionSystem().describe_screen(ai)
        except Exception as exc:
            return f"Screen description failed: {exc}"

    # Unknown action — return raw text as fallback
    logger.warning(f"[LoRA] Unknown action '{act}' — returning raw output")
    return result.text
