"""
JARVIS – Automation Plugin
===========================
Registers regex patterns that JARVIS uses to route voice commands to the
PyAutoGUI automation layer (commands/automation_commands.py).

Supported commands (examples):
    "open calculator and compute 2 + 3"
    "open calculator and do 10 divided by 5"
    "calculate 7 times 8"
    "open VS Code and write a Python program"
    "open VS Code and write a hello world script in Python"
    "write code in VS Code"
    "save the file"
    "undo"
    "copy"
    "paste"
    "press Ctrl S"
    "run the code"
    "format the code"
    "type hello world"
    "move the mouse to 500 300"
    "click at 800 400"
    "scroll down"
    "scroll up 5"
    "press enter"
    "press escape"
"""

import re
from plugins import plugin
from utils.helpers import logger


# ── Helper: extract language hint from user text ──────────────────────────────

def _detect_language(text: str) -> str:
    """Return the programming language mentioned in *text*, defaulting to 'python'."""
    text_lower = text.lower()
    if "javascript" in text_lower or "js" in text_lower:
        return "javascript"
    if "html" in text_lower:
        return "html"
    if "python" in text_lower:
        return "python"
    return "python"  # safe default


# ─────────────────────────────────────────────────────────────────────────────
#  1. Calculator — open + compute
# ─────────────────────────────────────────────────────────────────────────────

@plugin(
    name="calculator_compute",
    patterns=[
        # "open calculator and compute/do/calculate 2 + 3"
        r"\bopen\b.{0,20}\bcalculator\b.{0,30}(?:compute|do|calculate|perform|calculate)\b\s+(.+)",
        # "open calculator and 2 plus 3"
        r"\bopen\b.{0,20}\bcalculator\b.{0,30}(?:and|then)\s+(\d.+)",
        # "calculate 7 times 8"  (no need to open first)
        r"^(?:calculate|compute|solve|work out)\s+(.+)",
        # "what is 5 plus 3?"
        r"\bwhat(?:'s| is)\s+(\d[\d\s\+\-\*\/\.a-z]+)\??\s*$",
    ],
    description="Open Calculator and compute a math expression using keyboard automation.",
    priority=10,   # check early so it beats generic open_app patterns
)
def handle_calculator_compute(text: str, match) -> str:
    expression = match.group(1).strip().rstrip("?.")
    logger.info(f"[AutoPlugin] Calculator expression: {expression!r}")
    from commands.automation_commands import open_calculator_and_compute
    return open_calculator_and_compute(expression)


# ─────────────────────────────────────────────────────────────────────────────
#  2. VS Code — open + write code
# ─────────────────────────────────────────────────────────────────────────────

@plugin(
    name="vscode_write_code",
    patterns=[
        # "open VS Code and write a Python program"
        r"\bopen\b.{0,20}(?:vs code|vscode|visual studio code)\b.{0,60}"
        r"(?:write|type|create|generate|make)\b.{0,40}(?:program|script|code|function|class)?",
        # "write code in VS Code"
        r"\bwrite(?:\s+(?:a|some|new))?\s+(?:\w+\s+)?code\b.{0,30}"
        r"(?:in|into|on|using)\b.{0,20}(?:vs code|vscode|visual studio code)\b",
        # "open VS Code and write hello world in Python"
        r"\bopen\b.{0,20}(?:vs code|vscode)\b.{0,80}(?:in python|in javascript|in html)\b",
    ],
    description="Open VS Code and type code into the active editor using keyboard automation.",
    priority=10,
)
def handle_vscode_write(text: str, match) -> str:
    language = _detect_language(text)
    # Try to extract quoted code or use a template
    quoted = re.search(r'"([^"]+)"', text) or re.search(r"'([^']+)'", text)
    code_text = quoted.group(1) if quoted else language   # pass language → template
    logger.info(f"[AutoPlugin] VS Code write: lang={language!r}")
    from commands.automation_commands import open_vscode_and_write
    return open_vscode_and_write(code_text, language=language)


# ─────────────────────────────────────────────────────────────────────────────
#  3. Keyboard actions — whitelisted shortcuts
# ─────────────────────────────────────────────────────────────────────────────

@plugin(
    name="keyboard_action",
    patterns=[
        # "press Ctrl S", "press enter", "press escape"
        r"\bpress\b\s+(.+)",
        # "save the file", "undo", "copy", "paste", "select all"
        r"^(save|undo|redo|copy|cut|paste|select all|find|format(?: the)? code|"
        r"run(?: the)? code|comment(?: out)?|toggle terminal|"
        r"open terminal|close (?:tab|window)|minimize|maximise|maximize|"
        r"show desktop|lock(?:(?: the)? (?:screen|computer))?|"
        r"task manager|fullscreen|play(?: pause)?|next track|previous track|"
        r"mute media|enter|backspace|escape|delete|tab|page up|page down|"
        r"go to (?:start|beginning|end)|go home|switch window)\b.*",
    ],
    description="Execute whitelisted keyboard shortcuts (save, undo, copy, run code, etc.).",
    priority=20,
)
def handle_keyboard_action(text: str, match) -> str:
    # Extract just the action name — strip filler words
    raw_action = match.group(1).strip().lower()
    # Remove trailing noise like "the file", "it", "that"
    raw_action = re.sub(
        r"\s+(?:the file|the code|the window|the tab|it|that|please)$",
        "", raw_action
    ).strip()
    logger.info(f"[AutoPlugin] Keyboard action: {raw_action!r}")
    from commands.automation_commands import execute_keyboard_action
    return execute_keyboard_action(raw_action)


# ─────────────────────────────────────────────────────────────────────────────
#  4. Type text — dictate into active window
# ─────────────────────────────────────────────────────────────────────────────

@plugin(
    name="type_text",
    patterns=[
        # "type hello world"  /  "type 'hello world'"
        r"\btype\b\s+(?:out\s+|in\s+)?(?:the\s+(?:text\s+)?|the\s+words?\s+)?[\"']?(.+)[\"']?",
        # "dictate hello world"
        r"\bdictate\b\s+(.+)",
    ],
    description="Type arbitrary text into the currently focused window.",
    priority=25,
)
def handle_type_text(text: str, match) -> str:
    to_type = match.group(1).strip().strip("'\"")\
        .replace("\\n", "\n")   # allow literal \\n in voice command
    logger.info(f"[AutoPlugin] Type text: {to_type[:40]!r}")
    from commands.automation_commands import type_text
    return type_text(to_type)


# ─────────────────────────────────────────────────────────────────────────────
#  5. Mouse control
# ─────────────────────────────────────────────────────────────────────────────

@plugin(
    name="mouse_move",
    patterns=[
        # "move the mouse to 500 300" / "move mouse to x 500 y 300"
        r"\bmove\b.{0,20}\bmouse\b.{0,20}(?:to\s+)?(?:x\s*)?(\d{1,4})\s+(?:y\s*)?(\d{1,4})",
    ],
    description="Move the mouse to absolute screen coordinates.",
    priority=20,
)
def handle_mouse_move(text: str, match) -> str:
    x, y = int(match.group(1)), int(match.group(2))
    logger.info(f"[AutoPlugin] Mouse move: ({x}, {y})")
    from commands.automation_commands import move_mouse
    return move_mouse(x, y)


@plugin(
    name="mouse_click",
    patterns=[
        # "click at 800 400" / "right click at 200 300"
        r"\b(left|right|middle|double)?\s*click\b.{0,20}(?:at\s+)?(\d{1,4})\s+(\d{1,4})",
    ],
    description="Click the mouse at specific screen coordinates.",
    priority=20,
)
def handle_mouse_click(text: str, match) -> str:
    button  = (match.group(1) or "left").lower().replace("double", "left")
    clicks  = 2 if "double" in text.lower() else 1
    x, y    = int(match.group(2)), int(match.group(3))
    logger.info(f"[AutoPlugin] Mouse click: {button} ×{clicks} at ({x}, {y})")
    from commands.automation_commands import click_at
    return click_at(x, y, button=button, clicks=clicks)


@plugin(
    name="scroll",
    patterns=[
        # "scroll down 3" / "scroll up" / "scroll down"
        r"\bscroll\b\s+(up|down)(?:\s+(\d+))?",
    ],
    description="Scroll the mouse wheel up or down.",
    priority=20,
)
def handle_scroll(text: str, match) -> str:
    direction = match.group(1).lower()
    amount    = int(match.group(2)) if match.group(2) else 3
    logger.info(f"[AutoPlugin] Scroll {direction} ×{amount}")
    from commands.automation_commands import scroll
    return scroll(direction, amount)
