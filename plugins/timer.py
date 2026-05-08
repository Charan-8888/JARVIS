"""
JARVIS Built-in Plugin: Timer
Background countdown timer with TTS alert.
Say "set a timer for 5 minutes", "timer 30 seconds", "cancel timer", etc.
"""

import re
import threading
import time as _time
from plugins import plugin
from utils.helpers import logger

# ── Active timer registry ─────────────────────────────────
_timers: dict[str, threading.Timer] = {}


def _speak_safe(text: str) -> None:
    """Speak text without crashing if TTS fails."""
    try:
        from tts.speak import speak
        speak(text)
    except Exception as exc:
        logger.error(f"[Timer] TTS failed: {exc}")
        print(f"\n⏰ JARVIS Timer: {text}")


def _parse_duration(text: str) -> int:
    """
    Extract total seconds from a natural language duration string.
    Examples: "5 minutes", "30 seconds", "1 hour 30 minutes", "90s"
    Returns 0 if nothing found.
    """
    total = 0
    patterns = [
        (r"(\d+(?:\.\d+)?)\s*h(?:ours?)?",   3600),
        (r"(\d+(?:\.\d+)?)\s*m(?:in(?:utes?)?)?", 60),
        (r"(\d+(?:\.\d+)?)\s*s(?:ec(?:onds?)?)?", 1),
    ]
    for pattern, multiplier in patterns:
        m = re.search(pattern, text, re.I)
        if m:
            total += float(m.group(1)) * multiplier
    return int(total)


def _cancel_timer(name: str = "default") -> str:
    t = _timers.pop(name, None)
    if t:
        t.cancel()
        logger.info(f"[Timer] Cancelled: {name!r}")
        return f"Timer '{name}' cancelled."
    return "No active timer found to cancel."


def _list_timers() -> str:
    if not _timers:
        return "No timers are currently running."
    names = ", ".join(_timers.keys())
    return f"Active timers: {names}."


# ── Plugin handlers ───────────────────────────────────────

@plugin(
    name="timer_set",
    patterns=[
        r"\b(?:set|start|create)\s+(?:a\s+)?timer\s+(?:for\s+)?(.+)",
        r"\btimer\s+(?:for\s+)?(\d+\s*(?:hour|minute|second|min|sec|hr|h|m|s)\w*\s*)+",
        r"\b(?:remind me in|alert me in)\s+(.+)",
        r"\b(\d+)\s*(?:minute|second|hour|min|sec|hr)s?\s+timer\b",
    ],
    description="Sets a countdown timer with a TTS alert.",
    priority=8,
)
def handle_timer_set(text: str, match) -> str:
    seconds = _parse_duration(text)
    if seconds <= 0:
        return "I couldn't figure out the timer duration. Try saying 'set a timer for 5 minutes'."
    if seconds > 86400:
        return "Timer duration is too long (max 24 hours)."

    # Generate a human-readable label
    parts = []
    if seconds >= 3600:
        h = seconds // 3600
        parts.append(f"{h} hour{'s' if h != 1 else ''}")
        seconds %= 3600
    if seconds >= 60:
        m = seconds // 60
        parts.append(f"{m} minute{'s' if m != 1 else ''}")
        seconds %= 60
    if seconds:
        parts.append(f"{seconds} second{'s' if seconds != 1 else ''}")
    label = " and ".join(parts)
    total_seconds = int(_parse_duration(text))  # recompute from original

    # Cancel any existing default timer
    if "default" in _timers:
        _timers["default"].cancel()

    def _alert():
        _timers.pop("default", None)
        logger.info("[Timer] Timer elapsed!")
        _speak_safe(f"Your {label} timer is up!")

    t = threading.Timer(total_seconds, _alert)
    t.daemon = True
    t.start()
    _timers["default"] = t

    logger.info(f"[Timer] Set for {total_seconds}s ({label})")
    return f"Timer set for {label}."


@plugin(
    name="timer_cancel",
    patterns=[
        r"\b(?:cancel|stop|clear|remove)\s+(?:the\s+)?timer\b",
        r"\btimer\s+(?:cancel|stop|off)\b",
    ],
    description="Cancels the active countdown timer.",
    priority=8,
)
def handle_timer_cancel(text: str, match) -> str:
    return _cancel_timer("default")


@plugin(
    name="timer_status",
    patterns=[
        r"\b(?:timer status|how much time|time left|how long until|active timers?)\b",
    ],
    description="Reports active timer status.",
    priority=9,
)
def handle_timer_status(text: str, match) -> str:
    return _list_timers()
