"""
JARVIS – Automation Plugin
===========================
Registers ALL PyAutoGUI voice-command patterns.

Supported examples:
  "open calculator and compute 2 + 3"
  "calculate 7 times 8"
  "open VS Code and write a Python program"
  "save the file"  /  "undo"  /  "copy"  /  "paste"
  "press Ctrl S"   /  "press enter"
  "run the code"   /  "format the code"
  "type hello world"
  "move the mouse to 500 300"
  "click at 800 400"  /  "right click at 200 300"
  "double click at 500 400"
  "drag from 100 200 to 800 600"
  "scroll down 5"  /  "scroll up"
  "focus chrome"   /  "focus notepad"
  "list open windows"
  "take a screenshot"
  "screen size"    /  "where is the mouse"
  "hotkey ctrl alt t"
  "open notepad and type hello world"
  "zoom in"  /  "zoom out"  /  "snap left"
  "new tab"  /  "close tab"  /  "refresh"
  "volume up"  /  "mute"
"""

import re
from plugins import plugin
from utils.helpers import logger


# ─────────────────────────────────────────────────────────────────────────────
#  Helper
# ─────────────────────────────────────────────────────────────────────────────

def _detect_language(text: str) -> str:
    t = text.lower()
    if "javascript" in t or " js " in t:
        return "javascript"
    if "html" in t:
        return "html"
    return "python"


# ─────────────────────────────────────────────────────────────────────────────
#  1. Calculator
# ─────────────────────────────────────────────────────────────────────────────

@plugin(
    name="calculator_compute",
    patterns=[
        r"\bopen\b.{0,20}\bcalculator\b.{0,30}(?:compute|do|calculate|perform)\b\s+(.+)",
        r"\bopen\b.{0,20}\bcalculator\b.{0,30}(?:and|then)\s+(\d.+)",
        r"^(?:calculate|compute|solve|work out)\s+(.+)",
        r"\bwhat(?:'s| is)\s+(\d[\d\s\+\-\*\/\.a-z]+)\??\s*$",
    ],
    description="Open Calculator and compute a math expression.",
    priority=10,
)
def handle_calculator_compute(text: str, match) -> str:
    expression = match.group(1).strip().rstrip("?.")
    logger.info(f"[AutoPlugin] Calculator: {expression!r}")
    from commands.automation_commands import open_calculator_and_compute
    return open_calculator_and_compute(expression)


# ─────────────────────────────────────────────────────────────────────────────
#  2. VS Code — write code
# ─────────────────────────────────────────────────────────────────────────────

@plugin(
    name="vscode_write_code",
    patterns=[
        r"\bopen\b.{0,20}(?:vs code|vscode|visual studio code)\b.{0,60}"
        r"(?:write|type|create|generate|make)\b.{0,40}(?:program|script|code|function|class)?",
        r"\bwrite(?:\s+(?:a|some|new))?\s+(?:\w+\s+)?code\b.{0,30}"
        r"(?:in|into|on|using)\b.{0,20}(?:vs code|vscode|visual studio code)\b",
        r"\bopen\b.{0,20}(?:vs code|vscode)\b.{0,80}(?:in python|in javascript|in html)\b",
    ],
    description="Open VS Code and type code into the editor.",
    priority=10,
)
def handle_vscode_write(text: str, match) -> str:
    language = _detect_language(text)
    quoted = re.search(r'"([^"]+)"', text) or re.search(r"'([^']+)'", text)
    code_text = quoted.group(1) if quoted else language
    logger.info(f"[AutoPlugin] VS Code write: lang={language!r}")
    from commands.automation_commands import open_vscode_and_write
    return open_vscode_and_write(code_text, language=language)


# ─────────────────────────────────────────────────────────────────────────────
#  3. Open any app then type text in it
# ─────────────────────────────────────────────────────────────────────────────

@plugin(
    name="open_app_and_type",
    patterns=[
        # "open notepad and type hello world"
        r"\bopen\b\s+(\w[\w\s]{1,30}?)\s+and\s+type\s+(.+)",
        # "open notepad and write hello"
        r"\bopen\b\s+(\w[\w\s]{1,30}?)\s+and\s+write\s+(.+)",
    ],
    description="Open an application and type text into it.",
    priority=12,
)
def handle_open_and_type(text: str, match) -> str:
    app_name  = match.group(1).strip()
    text_body = match.group(2).strip().strip("\"'")
    logger.info(f"[AutoPlugin] Open '{app_name}' and type: {text_body[:30]!r}")
    from commands.automation_commands import open_app_and_type
    return open_app_and_type(app_name, text_body)


# ─────────────────────────────────────────────────────────────────────────────
#  4. Keyboard actions
# ─────────────────────────────────────────────────────────────────────────────

@plugin(
    name="keyboard_action",
    patterns=[
        r"\bpress\b\s+(.+)",
        r"^(save|undo|redo|copy|cut|paste|select all|find|find replace|"
        r"format(?: the)? code|run(?: the)? code|comment(?: out)?|"
        r"toggle terminal|open terminal|close (?:tab|window)|new tab|close tab|"
        r"minimize|maximise|maximize|snap left|snap right|"
        r"show desktop|lock(?:(?: the)? (?:screen|computer))?|"
        r"task manager|fullscreen|play(?: pause)?|pause|"
        r"next (?:track|song)|previous (?:track|song)|"
        r"mute(?: media)?|volume up|volume down|turn up volume|turn down volume|"
        r"enter|backspace|escape|delete|tab|page up|page down|space|"
        r"go to (?:start|beginning|end)|go home|switch window|"
        r"zoom in|zoom out|zoom reset|refresh|reload|"
        r"snip|snipping tool|emoji|emoji picker|"
        r"clipboard|clipboard history|action center|"
        r"windows search|open search|windows run|open run|windows settings|"
        r"screenshot key|f5|ctrl [a-z0-9]|alt f4|win [a-z])\\b.*",
    ],
    description="Execute whitelisted keyboard shortcuts.",
    priority=20,
)
def handle_keyboard_action(text: str, match) -> str:
    raw_action = match.group(1).strip().lower()
    raw_action = re.sub(
        r"\s+(?:the file|the code|the window|the tab|it|that|please)$",
        "", raw_action
    ).strip()
    logger.info(f"[AutoPlugin] Keyboard: {raw_action!r}")
    from commands.automation_commands import execute_keyboard_action
    return execute_keyboard_action(raw_action)


# ─────────────────────────────────────────────────────────────────────────────
#  5. Hotkey combos  ("hotkey ctrl alt t")
# ─────────────────────────────────────────────────────────────────────────────

@plugin(
    name="hotkey_combo",
    patterns=[
        r"\bhotkey\b\s+(.+)",
        r"\bpress hotkey\b\s+(.+)",
    ],
    description="Press an arbitrary hotkey combination (e.g. 'hotkey ctrl alt t').",
    priority=18,
)
def handle_hotkey(text: str, match) -> str:
    raw = match.group(1).strip().lower()
    # Normalise separators: "ctrl+alt+t" or "ctrl alt t" → ["ctrl","alt","t"]
    keys = re.split(r"[\s\+]+", raw)
    keys = [k for k in keys if k]
    logger.info(f"[AutoPlugin] Hotkey: {keys}")
    from commands.automation_commands import hotkey_combo
    return hotkey_combo(keys)


# ─────────────────────────────────────────────────────────────────────────────
#  6. Type text
# ─────────────────────────────────────────────────────────────────────────────

@plugin(
    name="type_text",
    patterns=[
        r"\btype\b\s+(?:out\s+|in\s+)?(?:the\s+(?:text\s+)?|the\s+words?\s+)?[\"']?(.+)[\"']?",
        r"\bdictate\b\s+(.+)",
    ],
    description="Type arbitrary text into the active window.",
    priority=25,
)
def handle_type_text(text: str, match) -> str:
    to_type = match.group(1).strip().strip("'\"")\
        .replace("\\n", "\n")
    logger.info(f"[AutoPlugin] Type: {to_type[:40]!r}")
    from commands.automation_commands import type_text
    return type_text(to_type)


# ─────────────────────────────────────────────────────────────────────────────
#  7. Mouse — move
# ─────────────────────────────────────────────────────────────────────────────

@plugin(
    name="mouse_move",
    patterns=[
        r"\bmove\b.{0,20}\bmouse\b.{0,20}(?:to\s+)?(?:x\s*)?(\d{1,4})\s+(?:y\s*)?(\d{1,4})",
    ],
    description="Move the mouse to absolute screen coordinates.",
    priority=20,
)
def handle_mouse_move(text: str, match) -> str:
    x, y = int(match.group(1)), int(match.group(2))
    logger.info(f"[AutoPlugin] Mouse move: ({x},{y})")
    from commands.automation_commands import move_mouse
    return move_mouse(x, y)


# ─────────────────────────────────────────────────────────────────────────────
#  8. Mouse — click / right-click / double-click
# ─────────────────────────────────────────────────────────────────────────────

@plugin(
    name="mouse_click",
    patterns=[
        r"\b(left|right|middle|double)?\s*click\b.{0,20}(?:at\s+)?(\d{1,4})\s+(\d{1,4})",
    ],
    description="Click the mouse at specific coordinates.",
    priority=20,
)
def handle_mouse_click(text: str, match) -> str:
    btn_word = (match.group(1) or "left").lower()
    clicks   = 2 if btn_word == "double" else 1
    button   = "left" if btn_word == "double" else btn_word
    x, y     = int(match.group(2)), int(match.group(3))
    logger.info(f"[AutoPlugin] Click: {button} ×{clicks} at ({x},{y})")
    from commands.automation_commands import click_at
    return click_at(x, y, button=button, clicks=clicks)


# ─────────────────────────────────────────────────────────────────────────────
#  9. Mouse — drag
# ─────────────────────────────────────────────────────────────────────────────

@plugin(
    name="mouse_drag",
    patterns=[
        # "drag from 100 200 to 800 600"
        r"\bdrag\b.{0,20}(?:from\s+)?(\d{1,4})\s+(\d{1,4}).{0,20}(?:to\s+)?(\d{1,4})\s+(\d{1,4})",
    ],
    description="Drag the mouse from one coordinate to another.",
    priority=20,
)
def handle_drag(text: str, match) -> str:
    x1, y1 = int(match.group(1)), int(match.group(2))
    x2, y2 = int(match.group(3)), int(match.group(4))
    logger.info(f"[AutoPlugin] Drag: ({x1},{y1}) → ({x2},{y2})")
    from commands.automation_commands import drag_mouse
    return drag_mouse(x1, y1, x2, y2)


# ─────────────────────────────────────────────────────────────────────────────
#  10. Scroll
# ─────────────────────────────────────────────────────────────────────────────

@plugin(
    name="scroll",
    patterns=[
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


# ─────────────────────────────────────────────────────────────────────────────
#  11. Focus window
# ─────────────────────────────────────────────────────────────────────────────

@plugin(
    name="focus_window",
    patterns=[
        r"\bfocus\b\s+(?:window\s+)?(?:on\s+)?(.+)",
        r"\bswitch to\b\s+(.+)",
        r"\bbring up\b\s+(.+)",
    ],
    description="Bring a window to the foreground by title fragment.",
    priority=15,
)
def handle_focus_window(text: str, match) -> str:
    title = match.group(1).strip().rstrip(".")
    logger.info(f"[AutoPlugin] Focus window: {title!r}")
    from commands.automation_commands import focus_window
    return focus_window(title)


# ─────────────────────────────────────────────────────────────────────────────
#  12. List open windows
# ─────────────────────────────────────────────────────────────────────────────

@plugin(
    name="list_windows",
    patterns=[
        r"\blist\b.{0,20}(?:open\s+)?windows\b",
        r"\bwhat\b.{0,20}windows.{0,20}(?:open|running|active)\b",
        r"\bshow\b.{0,20}(?:open\s+)?windows\b",
    ],
    description="List all currently open windows.",
    priority=15,
)
def handle_list_windows(text: str, match) -> str:
    from commands.automation_commands import list_open_windows
    return list_open_windows()


# ─────────────────────────────────────────────────────────────────────────────
#  13. Screenshot
# ─────────────────────────────────────────────────────────────────────────────

@plugin(
    name="pyautogui_screenshot",
    patterns=[
        r"\btake\b.{0,20}screenshot\b",
        r"\bcapture\b.{0,20}screen\b",
        r"\bgrab\b.{0,20}screenshot\b",
        r"\bscreenshot\b",
    ],
    description="Take a screenshot of the full screen.",
    priority=8,
)
def handle_screenshot(text: str, match) -> str:
    logger.info("[AutoPlugin] Screenshot")
    from commands.automation_commands import take_screenshot_auto
    return take_screenshot_auto()


# ─────────────────────────────────────────────────────────────────────────────
#  14. Region screenshot
# ─────────────────────────────────────────────────────────────────────────────

@plugin(
    name="region_screenshot",
    patterns=[
        # "screenshot region 0 0 800 600"
        r"\bscreenshot\b.{0,20}region\b.{0,10}(\d{1,4})\s+(\d{1,4})\s+(\d{1,4})\s+(\d{1,4})",
        r"\bcapture region\b.{0,10}(\d{1,4})\s+(\d{1,4})\s+(\d{1,4})\s+(\d{1,4})",
    ],
    description="Screenshot a specific screen region.",
    priority=9,
)
def handle_region_screenshot(text: str, match) -> str:
    x, y, w, h = int(match.group(1)), int(match.group(2)), int(match.group(3)), int(match.group(4))
    logger.info(f"[AutoPlugin] Region screenshot: ({x},{y},{w},{h})")
    from commands.automation_commands import take_region_screenshot
    return take_region_screenshot(x, y, w, h)


# ─────────────────────────────────────────────────────────────────────────────
#  15. Screen size / mouse position
# ─────────────────────────────────────────────────────────────────────────────

@plugin(
    name="screen_size",
    patterns=[
        r"\b(?:screen|display|monitor)\s+(?:size|resolution|dimensions?)\b",
        r"\bwhat(?:'s| is) (?:the )?(?:screen|display) (?:size|resolution)\b",
    ],
    description="Return the current screen resolution.",
    priority=15,
)
def handle_screen_size(text: str, match) -> str:
    from commands.automation_commands import get_screen_size
    return get_screen_size()


@plugin(
    name="mouse_position",
    patterns=[
        r"\b(?:where(?:'s| is)(?: the)? mouse|mouse position|mouse location|mouse coordinates?)\b",
        r"\bwhere am i\b",
    ],
    description="Return the current mouse cursor position.",
    priority=15,
)
def handle_mouse_pos(text: str, match) -> str:
    from commands.automation_commands import get_mouse_position
    return get_mouse_position()
