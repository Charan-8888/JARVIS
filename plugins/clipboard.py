"""
JARVIS Built-in Plugin: Clipboard
Read from and write to the Windows clipboard.
Say "copy hello world to clipboard", "what's in my clipboard", "clear clipboard", etc.

Requires: pip install pyperclip
"""

import re
from plugins import plugin
from utils.helpers import logger

try:
    import pyperclip
    _CLIP_OK = True
except ImportError:
    _CLIP_OK = False
    logger.warning("[Clipboard] pyperclip not installed. Run: pip install pyperclip")


def _check() -> bool:
    if not _CLIP_OK:
        return False
    try:
        # Verify clipboard access (can fail if no display/X server on Linux)
        pyperclip.paste()
        return True
    except Exception as exc:
        logger.error(f"[Clipboard] Clipboard not accessible: {exc}")
        return False


# ── Plugin handlers ───────────────────────────────────────

@plugin(
    name="clipboard_read",
    patterns=[
        r"\b(?:what(?:'s| is) in|read|get|show|paste from)\s+(?:my\s+)?clipboard\b",
        r"\bclipboard\s+(?:content|text|value)\b",
        r"\bwhat did i copy\b",
    ],
    description="Reads the current clipboard contents.",
    priority=15,
)
def handle_clipboard_read(text: str, match) -> str:
    if not _check():
        return "Clipboard access is not available. Install pyperclip: pip install pyperclip"
    try:
        content = pyperclip.paste()
        if not content:
            return "The clipboard is empty."
        preview = content[:200]
        suffix  = "…" if len(content) > 200 else ""
        return f"Clipboard contains: {preview}{suffix}"
    except Exception as exc:
        logger.error(f"[Clipboard] Read failed: {exc}")
        return "I couldn't read the clipboard."


@plugin(
    name="clipboard_write",
    patterns=[
        r"\b(?:copy|set|write|put|save)\s+[\"']?(.+?)[\"']?\s+to(?:\s+(?:my|the))?\s+clipboard\b",
        r"\bclipboard\s+(?:copy|set|save)\s+[\"']?(.+)[\"']?\b",
    ],
    description="Copies text to the clipboard.",
    priority=14,
)
def handle_clipboard_write(text: str, match) -> str:
    if not _check():
        return "Clipboard access is not available. Install pyperclip: pip install pyperclip"

    # Extract text to copy
    content = match.group(1).strip().strip("\"'") if match.lastindex else ""
    if not content:
        # Try to extract anything after "copy" / "set" etc.
        m2 = re.search(
            r"\b(?:copy|set|write|put|save)\s+[\"']?(.+?)[\"']?\s+to\b",
            text, re.I
        )
        content = m2.group(1).strip() if m2 else ""

    if not content:
        return "What text would you like me to copy? Try: 'copy hello world to clipboard'."

    try:
        pyperclip.copy(content)
        logger.info(f"[Clipboard] Copied: {content[:60]}")
        preview = content[:80] + ("…" if len(content) > 80 else "")
        return f"Copied to clipboard: {preview}"
    except Exception as exc:
        logger.error(f"[Clipboard] Write failed: {exc}")
        return "I couldn't write to the clipboard."


@plugin(
    name="clipboard_clear",
    patterns=[
        r"\b(?:clear|wipe|empty|erase)\s+(?:my\s+)?clipboard\b",
        r"\bclipboard\s+(?:clear|wipe|empty|erase)\b",
    ],
    description="Clears the clipboard.",
    priority=15,
)
def handle_clipboard_clear(text: str, match) -> str:
    if not _check():
        return "Clipboard access is not available. Install pyperclip: pip install pyperclip"
    try:
        pyperclip.copy("")
        logger.info("[Clipboard] Cleared.")
        return "Clipboard cleared."
    except Exception as exc:
        logger.error(f"[Clipboard] Clear failed: {exc}")
        return "I couldn't clear the clipboard."
