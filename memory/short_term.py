"""
JARVIS – Short-Term Memory
Stores the current session's conversation as a sliding window of turns.
Formatted as Ollama-compatible message dicts for direct use in API calls.
"""

from collections import deque
from typing import List, Dict

from config.settings import SHORT_TERM_LIMIT
from utils.helpers import logger


class ShortTermMemory:
    """
    A rolling window of the last N conversation turns (user + assistant).
    Each turn is stored as an Ollama message dict:
        {"role": "user"|"assistant", "content": "..."}
    """

    def __init__(self, limit: int = SHORT_TERM_LIMIT) -> None:
        # Each slot = one message (user or assistant), so max pairs = limit/2
        self._messages: deque = deque(maxlen=limit * 2)
        self.limit = limit

    # ── Write ──────────────────────────────────────────────
    def add_user(self, text: str) -> None:
        """Record a user message."""
        self._messages.append({"role": "user", "content": text})
        logger.debug(f"[STM] user: {text[:60]}…" if len(text) > 60 else f"[STM] user: {text}")

    def add_assistant(self, text: str) -> None:
        """Record an assistant (JARVIS) message."""
        self._messages.append({"role": "assistant", "content": text})
        logger.debug(f"[STM] assistant: {text[:60]}…" if len(text) > 60 else f"[STM] assistant: {text}")

    # ── Read ───────────────────────────────────────────────
    def get_messages(self) -> List[Dict[str, str]]:
        """Return the full message list for use as Ollama context."""
        return list(self._messages)

    def get_last_user(self) -> str:
        """Return the most recent user message text."""
        for msg in reversed(self._messages):
            if msg["role"] == "user":
                return msg["content"]
        return ""

    # ── Housekeeping ───────────────────────────────────────
    def clear(self) -> None:
        """Wipe all messages (e.g., on session end or /reset command)."""
        self._messages.clear()
        logger.info("[STM] Short-term memory cleared.")

    def __len__(self) -> int:
        return len(self._messages)

    def __repr__(self) -> str:
        return f"<ShortTermMemory turns={len(self._messages)//2} limit={self.limit}>"
