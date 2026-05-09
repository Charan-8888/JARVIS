"""
JARVIS – AI Brain
Interfaces with Ollama to generate conversational responses.
Injects short-term conversation history and relevant long-term memories
as context for every request.

Multi-model routing:
    Simple / conversational queries  → FAST_MODEL (phi3, tinyllama, etc.)
    Complex / code / reasoning       → MODEL (qwen2.5, llama3, etc.)
"""

import re
import time
from functools import lru_cache
from typing import Optional, Generator

import ollama

from config.settings import MODEL, FALLBACK_MODEL, OLLAMA_HOST
from memory.short_term import ShortTermMemory
from memory.long_term import LongTermMemory
from utils.helpers import logger

# ── Complexity heuristics ─────────────────────────────────
# These patterns are cheap enough that a fast model handles them fine.
_SIMPLE_RE = re.compile(
    r"\b("
    r"hi|hello|hey|howdy|yo|greetings|good (?:morning|afternoon|evening|night)"
    r"|how are you|what(?:'s| is) up|thank(?:s| you)"
    r"|yes|no|okay|ok|sure|alright|got it"
    r"|what(?:'s| is) (?:your name|your purpose|jarvis)"
    r"|tell me a (?:fact|story)"
    r"|(?:what|who|when|where) is .{0,40}"
    r"|define .{0,30}"
    r"|translate .{0,50}"
    r")\b",
    re.I,
)

# ── System prompt ─────────────────────────────────────────
_SYSTEM_PROMPT = """You are JARVIS, a fully local AI assistant that runs on the user's personal Windows PC.

Personality:
- Professional yet friendly — like Tony Stark's JARVIS
- Concise and direct — 1-4 sentences unless more detail is requested
- Speak in plain English suitable for text-to-speech (no markdown, bullets, or code blocks unless asked)
- If you don't know something, say so honestly

Your Capabilities (autonomous — you actually DO these, you don't just talk about them):
- Send messages via WhatsApp, Telegram, Discord ("message John that I'll be late")
- Make voice/video calls ("call Mom on WhatsApp")
- Compose and send emails
- Play music on Spotify or YouTube ("play Blinding Lights")
- Navigate anywhere ("directions to the airport")
- Set reminders and alarms
- Search the web and Wikipedia
- Open any application on Windows
- Create, delete, and manage files
- Control system: volume, screenshot, shutdown, restart
- Remember people's contact details and preferences
- Order food from Zomato/Swiggy

Rules:
- Always ask permission before executing any action that affects the PC
- Never make up facts
- Be honest about being an AI
- When the user gives a goal (like "message John"), figure out the best way to achieve it
- Keep responses short unless the user asks for elaboration
"""


class AIEngine:
    """
    Wraps the Ollama API for generating responses.
    Automatically includes conversation history and long-term memory context.
    Supports multi-model routing: fast model for simple queries.
    """

    # Prefer lightweight fast models in order of preference
    _FAST_MODEL_CANDIDATES = ["phi3", "phi", "tinyllama", "gemma:2b", "llama3.2:1b"]

    def __init__(
        self,
        short_term: ShortTermMemory,
        long_term: LongTermMemory,
    ) -> None:
        self._stm         = short_term
        self._ltm         = long_term
        self._model       = MODEL
        self._fast_model: Optional[str] = None   # set by _verify_model()
        self._client      = ollama.Client(host=OLLAMA_HOST)
        self._verify_model()

    # ── Model Verification ─────────────────────────────────
    def _verify_model(self) -> None:
        """Check Ollama is running, resolve main model, and detect fast model."""
        try:
            available = [m.model for m in self._client.list().models]

            # ── Main model ────────────────────────────────
            matches = [m for m in available if self._model in m]
            if not matches:
                logger.warning(
                    f"Model '{self._model}' not found in Ollama. "
                    f"Available: {available}. Trying fallback '{FALLBACK_MODEL}'."
                )
                fb_matches = [m for m in available if FALLBACK_MODEL in m]
                if fb_matches:
                    self._model = fb_matches[0]
                    logger.info(f"Using fallback model: {self._model}")
                else:
                    logger.error("No suitable model found. Run: ollama pull qwen2.5")
            else:
                self._model = matches[0]
                logger.info(f"AI model ready: {self._model}")

            # ── Fast model (optional) ─────────────────────
            for candidate in self._FAST_MODEL_CANDIDATES:
                hit = next((m for m in available if candidate in m), None)
                if hit and hit != self._model:
                    self._fast_model = hit
                    logger.info(f"Fast model detected: {self._fast_model} (used for simple queries)")
                    break
            if not self._fast_model:
                logger.debug("No separate fast model found; all queries will use the primary model.")

        except Exception as exc:
            logger.error(f"Cannot connect to Ollama at {OLLAMA_HOST}: {exc}")
            logger.warning("Make sure Ollama is running: ollama serve")

    # ── Complexity Classification ──────────────────────────
    @staticmethod
    @lru_cache(maxsize=512)
    def classify_complexity(text: str) -> str:
        """
        Heuristically classify whether a query needs the full model.
        lru_cache(512): same text never re-evaluated. O(T) → O(1) on hit.

        Returns:
            "simple"  – short conversational query, fast model is sufficient.
            "complex" – reasoning, code, analysis; requires the primary model.
        """
        word_count = len(text.split())
        # Very long inputs are always complex
        if word_count > 40:
            return "complex"
        # Code / reasoning keywords → complex
        if re.search(
            r"\b(code|function|class|script|algorithm|debug|explain|analyse|analyze"
            r"|summarise|summarize|compare|difference|pros|cons|why|how does|implement)\b",
            text, re.I,
        ):
            return "complex"
        # Simple conversational pattern match
        if _SIMPLE_RE.search(text):
            return "simple"
        # Default: treat as complex (safe side)
        return "complex"

    # ── Response Generation ────────────────────────────────
    def chat(self, user_text: str, force_model: Optional[str] = None) -> str:
        """
        Generate a complete response to user_text.

        Multi-model routing:
            - If a fast model is available and the query is "simple", uses it.
            - Complex queries always go to the primary model.
            - force_model overrides routing (use model name or "fast"/"main").

        Returns the full response string.
        """
        # ── Model selection ────────────────────────────────
        if force_model == "fast" and self._fast_model:
            selected = self._fast_model
        elif force_model == "main" or force_model is None and not self._fast_model:
            selected = self._model
        elif force_model and force_model not in ("fast", "main"):
            selected = force_model   # explicit model name
        else:
            # Auto-route based on complexity
            complexity = self.classify_complexity(user_text)
            if complexity == "simple" and self._fast_model:
                selected = self._fast_model
                logger.debug(f"[Routing] simple → fast model ({self._fast_model})")
            else:
                selected = self._model
                logger.debug(f"[Routing] complex → primary model ({self._model})")

        messages = self._build_messages(user_text)
        start = time.time()
        try:
            response = self._client.chat(model=selected, messages=messages)
            reply = response.message.content.strip()
            elapsed = time.time() - start
            tag = f"[{selected}]"
            logger.info(
                f"AI response {tag} ({elapsed:.1f}s): {reply[:80]}…"
                if len(reply) > 80 else
                f"AI response {tag} ({elapsed:.1f}s): {reply}"
            )
            return reply
        except Exception as exc:
            logger.error(f"Ollama chat error ({selected}): {exc}")
            return "I'm sorry, I encountered an error connecting to my AI model. Please ensure Ollama is running."

    @property
    def active_model(self) -> str:
        """The primary model currently in use."""
        return self._model

    @property
    def fast_model(self) -> Optional[str]:
        """The fast routing model, or None if unavailable."""
        return self._fast_model

    def stream_chat(self, user_text: str) -> Generator[str, None, None]:
        """
        Stream response tokens. Yields string chunks as they arrive.
        """
        messages = self._build_messages(user_text)
        try:
            for chunk in self._client.chat(
                model=self._model,
                messages=messages,
                stream=True,
            ):
                token = chunk.message.content
                if token:
                    yield token
        except Exception as exc:
            logger.error(f"Ollama stream error: {exc}")
            yield "I'm sorry, I encountered an error with the AI model."

    # ── Context Building ───────────────────────────────────
    def _build_messages(self, user_text: str) -> list:
        """
        Construct the full message list:
          1. System prompt
          2. Relevant long-term memories injected as system context
          3. Short-term conversation history
          4. Current user message
        """
        messages = [{"role": "system", "content": _SYSTEM_PROMPT}]

        # Inject relevant long-term memories
        memories = self._ltm.recall(user_text, n=3)
        if memories:
            mem_block = "Relevant things I know about the user:\n" + "\n".join(f"- {m}" for m in memories)
            messages.append({"role": "system", "content": mem_block})

        # Add conversation history
        messages.extend(self._stm.get_messages())

        # Add current message
        messages.append({"role": "user", "content": user_text})
        return messages

    # ── Model Switching ────────────────────────────────────
    def switch_model(self, model_name: str) -> bool:
        """Switch to a different Ollama model at runtime."""
        try:
            available = [m.model for m in self._client.list().models]
            matches = [m for m in available if model_name in m]
            if matches:
                self._model = matches[0]
                logger.info(f"Switched to model: {self._model}")
                return True
            logger.warning(f"Model '{model_name}' not found. Available: {available}")
            return False
        except Exception as exc:
            logger.error(f"Model switch failed: {exc}")
            return False
