"""
JARVIS – Code Assistant Commands
Handles code generation, explanation, debugging, and refactoring
via the AI engine. Returns formatted code blocks suitable for
display in the GUI or terminal.
"""

import re
from typing import Optional

from utils.helpers import logger


# Patterns that indicate a coding request
_CODE_PATTERNS = [
    re.compile(r"\b(write|create|generate|make)\b.+\b(code|function|class|script|program)\b", re.I),
    re.compile(r"\b(fix|debug|correct)\b.+\b(code|error|bug|exception)\b", re.I),
    re.compile(r"\b(explain|what does)\b.+\b(code|function|this)\b", re.I),
    re.compile(r"\b(refactor|optimise|optimize|improve)\b.+\b(code|function)\b", re.I),
    re.compile(r"\bhow (do|can|would) (i|you)\b.+\bin (python|javascript|java|c\+\+|rust|go)\b", re.I),
    re.compile(r"\bwrite (a|an|me)\b.+\b(in|using) (python|javascript|java|c\+\+|rust|go)\b", re.I),
]

# Languages JARVIS recognises
SUPPORTED_LANGUAGES = {
    "python", "javascript", "typescript", "java", "c++", "c",
    "rust", "go", "bash", "powershell", "sql", "html", "css",
    "kotlin", "swift", "ruby", "php",
}


def is_code_request(text: str) -> bool:
    """Return True if the user's text looks like a coding question."""
    return any(p.search(text) for p in _CODE_PATTERNS)


def detect_language(text: str) -> str:
    """Guess the programming language mentioned in the request."""
    for lang in SUPPORTED_LANGUAGES:
        if re.search(rf"\b{re.escape(lang)}\b", text, re.I):
            return lang
    return "python"   # sensible default


def build_code_prompt(user_text: str) -> str:
    """
    Wrap the user's coding request in a structured prompt that tells
    the AI to respond with clean, well-commented code.
    """
    lang = detect_language(user_text)
    return (
        f"You are an expert {lang} programmer. "
        f"Respond with clean, well-commented {lang} code only — no markdown explanation outside the code block. "
        f"Use a ```{lang} ... ``` fenced code block. "
        f"Task: {user_text}"
    )


def extract_code_blocks(response: str) -> list[dict]:
    """
    Parse fenced code blocks from an LLM response.

    Returns a list of dicts:
        [{"language": "python", "code": "..."}, ...]
    """
    pattern = re.compile(r"```(\w*)\n(.*?)```", re.DOTALL)
    blocks = []
    for m in pattern.finditer(response):
        lang = m.group(1).strip() or "text"
        code = m.group(2).strip()
        blocks.append({"language": lang, "code": code})
    return blocks


def save_code_to_file(code: str, language: str, filename: Optional[str] = None) -> str:
    """
    Save a code block to the Desktop (or specified path).
    Returns the path as a string.
    """
    from pathlib import Path
    from datetime import datetime

    ext_map = {
        "python": ".py", "javascript": ".js", "typescript": ".ts",
        "java": ".java", "c++": ".cpp", "c": ".c", "rust": ".rs",
        "go": ".go", "bash": ".sh", "powershell": ".ps1",
        "sql": ".sql", "html": ".html", "css": ".css",
    }

    ext = ext_map.get(language.lower(), ".txt")
    if not filename:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"jarvis_code_{ts}{ext}"

    dest = Path.home() / "Desktop" / filename
    dest.write_text(code, encoding="utf-8")
    logger.info(f"[Code] Saved to: {dest}")
    return str(dest)
