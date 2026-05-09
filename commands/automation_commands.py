"""
JARVIS – Automation Commands (PyAutoGUI)
========================================
Full desktop automation via PyAutoGUI + Win32 ctypes.
Move mouse to (0,0) at any time to trigger the fail-safe abort.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import re
import subprocess
import time
from functools import lru_cache
from typing import Optional

import pyautogui

from utils.helpers import logger
from core.permissions import request_permission, RiskLevel

# ── Safety ────────────────────────────────────────────────
pyautogui.FAILSAFE = True
pyautogui.PAUSE    = 0.05

_CALC_LAUNCH_WAIT   = 3.0
_VSCODE_LAUNCH_WAIT = 5.0
_APP_LAUNCH_WAIT    = 2.5


# ═══════════════════════════════════════════════════════════
#  SECTION 1 — Window Focus (Win32 / ctypes)
# ═══════════════════════════════════════════════════════════

user32 = ctypes.windll.user32


def _enum_windows(fragment: str) -> list[int]:
    fragment = fragment.lower()
    results: list[int] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
    def _cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                if fragment in buf.value.lower():
                    results.append(hwnd)
        return True

    user32.EnumWindows(_cb, 0)
    return results


def _focus_hwnd(hwnd: int) -> None:
    user32.ShowWindow(hwnd, 9)   # SW_RESTORE
    time.sleep(0.2)
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.4)


def _get_window_center(hwnd: int) -> tuple[int, int]:
    rect = ctypes.wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return (rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2


def _focus_and_click(title_fragment: str, retries: int = 12, delay: float = 0.5) -> bool:
    for attempt in range(1, retries + 1):
        hwnds = _enum_windows(title_fragment)
        if hwnds:
            hwnd = hwnds[0]
            _focus_hwnd(hwnd)
            cx, cy = _get_window_center(hwnd)
            pyautogui.click(cx, cy)
            time.sleep(0.3)
            return True
        logger.debug(f"[Automation] Waiting for '{title_fragment}' ({attempt}/{retries})…")
        time.sleep(delay)
    logger.warning(f"[Automation] Window '{title_fragment}' not found.")
    return False


# ═══════════════════════════════════════════════════════════
#  SECTION 2 — Screen info
# ═══════════════════════════════════════════════════════════

def get_screen_size() -> str:
    w, h = pyautogui.size()
    return f"Screen resolution is {w} × {h} pixels."


def get_mouse_position() -> str:
    x, y = pyautogui.position()
    return f"Mouse is at ({x}, {y})."


# ═══════════════════════════════════════════════════════════
#  SECTION 3 — Mouse control
# ═══════════════════════════════════════════════════════════

def move_mouse(x: int, y: int, duration: float = 0.3) -> str:
    sw, sh = pyautogui.size()
    x, y = max(1, min(x, sw - 1)), max(1, min(y, sh - 1))
    try:
        pyautogui.moveTo(x, y, duration=duration)
        return f"Mouse moved to ({x}, {y})."
    except pyautogui.FailSafeException:
        return "Aborted — fail-safe triggered."


def click_at(x: int, y: int, button: str = "left", clicks: int = 1) -> str:
    button = button if button in ("left", "right", "middle") else "left"
    sw, sh = pyautogui.size()
    x, y = max(1, min(x, sw - 1)), max(1, min(y, sh - 1))
    try:
        pyautogui.click(x, y, button=button, clicks=clicks, interval=0.1)
        return f"Clicked {button} ×{clicks} at ({x}, {y})."
    except pyautogui.FailSafeException:
        return "Aborted — fail-safe triggered."


def double_click_at(x: int, y: int) -> str:
    sw, sh = pyautogui.size()
    x, y = max(1, min(x, sw - 1)), max(1, min(y, sh - 1))
    try:
        pyautogui.doubleClick(x, y)
        return f"Double-clicked at ({x}, {y})."
    except pyautogui.FailSafeException:
        return "Aborted — fail-safe triggered."


def right_click_at(x: int, y: int) -> str:
    sw, sh = pyautogui.size()
    x, y = max(1, min(x, sw - 1)), max(1, min(y, sh - 1))
    try:
        pyautogui.rightClick(x, y)
        return f"Right-clicked at ({x}, {y})."
    except pyautogui.FailSafeException:
        return "Aborted — fail-safe triggered."


def drag_mouse(x1: int, y1: int, x2: int, y2: int, duration: float = 0.5, button: str = "left") -> str:
    sw, sh = pyautogui.size()
    x1, y1 = max(1, min(x1, sw-1)), max(1, min(y1, sh-1))
    x2, y2 = max(1, min(x2, sw-1)), max(1, min(y2, sh-1))
    try:
        pyautogui.moveTo(x1, y1, duration=0.2)
        pyautogui.dragTo(x2, y2, duration=duration, button=button)
        return f"Dragged from ({x1},{y1}) to ({x2},{y2})."
    except pyautogui.FailSafeException:
        return "Aborted — fail-safe triggered."


def scroll(direction: str = "down", amount: int = 3) -> str:
    clicks = abs(amount) if direction == "up" else -abs(amount)
    try:
        pyautogui.scroll(clicks)
        return f"Scrolled {direction} by {amount}."
    except pyautogui.FailSafeException:
        return "Aborted — fail-safe triggered."


# ═══════════════════════════════════════════════════════════
#  SECTION 4 — Keyboard / text
# ═══════════════════════════════════════════════════════════

def _type_multiline(text: str) -> None:
    for i, line in enumerate(text.split("\n")):
        if line:
            pyautogui.typewrite(line, interval=0.03)
        if i < len(text.split("\n")) - 1:
            pyautogui.press("enter")
            time.sleep(0.04)


def type_text(text: str) -> str:
    """Type text into active window. Requires HIGH permission (always prompts)."""
    if not text:
        return "No text to type."
    if not request_permission(
        f"Type text into active window: \"{text[:60]}{'...' if len(text)>60 else ''}\"",
        RiskLevel.HIGH,
        category="automation",
    ):
        return "Cancelled — type text not approved."
    try:
        _type_multiline(text)
        return f"Typed: {text[:60]}{'…' if len(text) > 60 else ''}"
    except pyautogui.FailSafeException:
        return "Aborted — fail-safe triggered."


def press_key(key: str) -> str:
    """Press a single key by name (e.g. 'enter', 'escape', 'f5')."""
    try:
        pyautogui.press(key.lower().strip())
        return f"Pressed {key}."
    except Exception as e:
        return f"Could not press '{key}': {e}"


def hotkey_combo(keys: list[str]) -> str:
    """Press a hotkey combination. Requires MEDIUM permission."""
    combo_str = " + ".join(keys)
    if not request_permission(
        f"Press hotkey: {combo_str}",
        RiskLevel.MEDIUM,
        category="automation",
        always_allow_key=f"automation::hotkey::{combo_str.lower()}",
    ):
        return f"Cancelled — hotkey '{combo_str}' not approved."
    try:
        pyautogui.hotkey(*[k.lower().strip() for k in keys])
        return f"Pressed {combo_str}."
    except pyautogui.FailSafeException:
        return "Aborted — fail-safe triggered."
    except Exception as e:
        return f"Could not press hotkey: {e}"


# ═══════════════════════════════════════════════════════════
#  SECTION 5 — Keyboard actions (whitelist)
# ═══════════════════════════════════════════════════════════

_KEYBOARD_ACTIONS: dict[str, tuple[list[str], str]] = {
    "save":             (["ctrl", "s"],              "Saved (Ctrl+S)."),
    "save_as":          (["ctrl", "shift", "s"],     "Save As (Ctrl+Shift+S)."),
    "undo":             (["ctrl", "z"],              "Undone (Ctrl+Z)."),
    "redo":             (["ctrl", "y"],              "Redone (Ctrl+Y)."),
    "copy":             (["ctrl", "c"],              "Copied (Ctrl+C)."),
    "cut":              (["ctrl", "x"],              "Cut (Ctrl+X)."),
    "paste":            (["ctrl", "v"],              "Pasted (Ctrl+V)."),
    "select_all":       (["ctrl", "a"],              "Selected all (Ctrl+A)."),
    "find":             (["ctrl", "f"],              "Find (Ctrl+F)."),
    "find_replace":     (["ctrl", "h"],              "Find & Replace (Ctrl+H)."),
    "new":              (["ctrl", "n"],              "New file (Ctrl+N)."),
    "new_tab":          (["ctrl", "t"],              "New tab (Ctrl+T)."),
    "close":            (["ctrl", "w"],              "Closed tab (Ctrl+W)."),
    "close_tab":        (["ctrl", "w"],              "Closed tab (Ctrl+W)."),
    "open":             (["ctrl", "o"],              "Open file (Ctrl+O)."),
    "print":            (["ctrl", "p"],              "Print (Ctrl+P)."),
    "refresh":          (["f5"],                     "Refreshed (F5)."),
    "reload":           (["f5"],                     "Reloaded (F5)."),
    "go_to_line":       (["ctrl", "g"],              "Go to Line (Ctrl+G)."),
    "home":             (["ctrl", "home"],           "Jumped to start."),
    "end":              (["ctrl", "end"],            "Jumped to end."),
    "page_up":          (["pageup"],                 "Page up."),
    "page_down":        (["pagedown"],               "Page down."),
    "toggle_terminal":  (["ctrl", "grave"],          "Toggled terminal."),
    "run_code":         (["ctrl", "f5"],             "Ran file (Ctrl+F5)."),
    "format_code":      (["shift", "alt", "f"],      "Formatted document."),
    "comment":          (["ctrl", "slash"],          "Toggled comment."),
    "fullscreen":       (["f11"],                    "Toggled fullscreen."),
    "minimize":         (["win", "down"],            "Minimised window."),
    "maximize":         (["win", "up"],              "Maximised window."),
    "snap_left":        (["win", "left"],            "Snapped window left."),
    "snap_right":       (["win", "right"],           "Snapped window right."),
    "switch_window":    (["alt", "tab"],             "Switched window."),
    "close_window":     (["alt", "f4"],              "Closed window."),
    "task_manager":     (["ctrl", "shift", "escape"],"Opened Task Manager."),
    "lock":             (["win", "l"],               "Screen locked."),
    "desktop":          (["win", "d"],               "Show desktop."),
    "action_center":    (["win", "a"],               "Opened Action Center."),
    "notification":     (["win", "n"],               "Opened Notification panel."),
    "search":           (["win", "s"],               "Opened Windows Search."),
    "run":              (["win", "r"],               "Opened Run dialog."),
    "settings_shortcut":(["win", "i"],               "Opened Windows Settings."),
    "play_pause":       (["playpause"],              "Play/Pause."),
    "next_track":       (["nexttrack"],              "Next track."),
    "prev_track":       (["prevtrack"],              "Previous track."),
    "mute_media":       (["volumemute"],             "Muted."),
    "volume_up":        (["volumeup"],               "Volume up."),
    "volume_down":      (["volumedown"],             "Volume down."),
    "enter":            (["enter"],                  "Enter."),
    "backspace":        (["backspace"],              "Backspace."),
    "tab":              (["tab"],                    "Tab."),
    "escape":           (["escape"],                 "Escape."),
    "delete":           (["delete"],                 "Delete."),
    "space":            (["space"],                  "Space."),
    "up":               (["up"],                     "Up arrow."),
    "down":             (["down"],                   "Down arrow."),
    "left":             (["left"],                   "Left arrow."),
    "right":            (["right"],                  "Right arrow."),
    "screenshot_key":   (["win", "shift", "s"],      "Snip tool opened."),
    "emoji":            (["win", "period"],          "Emoji picker opened."),
    "clipboard_history":(["win", "v"],               "Clipboard history opened."),
    "zoom_in":          (["ctrl", "equal"],          "Zoomed in."),
    "zoom_out":         (["ctrl", "minus"],          "Zoomed out."),
    "zoom_reset":       (["ctrl", "0"],              "Zoom reset."),
}

_ACTION_ALIASES: dict[str, str] = {
    "ctrl s": "save", "control s": "save",
    "ctrl z": "undo", "control z": "undo",
    "ctrl y": "redo", "control y": "redo",
    "ctrl c": "copy", "control c": "copy",
    "ctrl v": "paste", "control v": "paste",
    "ctrl a": "select_all", "control a": "select_all",
    "ctrl t": "new_tab", "control t": "new_tab",
    "ctrl w": "close_tab", "control w": "close_tab",
    "ctrl p": "print", "control p": "print",
    "ctrl f": "find", "control f": "find",
    "ctrl h": "find_replace", "control h": "find_replace",
    "ctrl n": "new", "control n": "new",
    "ctrl o": "open", "control o": "open",
    "alt f4": "close_window", "alt tab": "switch_window",
    "win d": "desktop", "win l": "lock",
    "win r": "run", "win s": "search",
    "run code": "run_code", "execute": "run_code",
    "format": "format_code", "format the code": "format_code",
    "comment out": "comment", "uncomment": "comment",
    "terminal": "toggle_terminal", "open terminal": "toggle_terminal",
    "show desktop": "desktop",
    "lock screen": "lock", "lock computer": "lock", "lock the screen": "lock",
    "task manager": "task_manager",
    "play pause": "play_pause", "pause": "play_pause",
    "next song": "next_track", "next track": "next_track",
    "previous song": "prev_track", "previous track": "prev_track",
    "mute": "mute_media", "mute media": "mute_media",
    "volume up": "volume_up", "turn up volume": "volume_up",
    "volume down": "volume_down", "turn down volume": "volume_down",
    "snap left": "snap_left", "snap right": "snap_right",
    "snip": "screenshot_key", "snipping tool": "screenshot_key",
    "emoji picker": "emoji", "open emoji": "emoji",
    "clipboard": "clipboard_history", "clipboard history": "clipboard_history",
    "zoom in": "zoom_in", "zoom out": "zoom_out", "zoom reset": "zoom_reset",
    "action center": "action_center",
    "windows search": "search", "open search": "search",
    "windows run": "run", "open run": "run",
    "windows settings": "settings_shortcut",
    "refresh": "refresh", "reload": "reload",
    "f5": "refresh",
    "select all": "select_all",
}


def execute_keyboard_action(action: str) -> str:
    """Execute a whitelisted keyboard shortcut by name. Requires MEDIUM permission."""
    if not action.strip():
        return "No action specified."

    key_s = action.strip().lower()
    key_u = re.sub(r"\s+", "_", key_s)

    resolved = (
        _ACTION_ALIASES.get(key_s) or
        _ACTION_ALIASES.get(key_u) or
        (key_u if key_u in _KEYBOARD_ACTIONS else None) or
        (key_s if key_s in _KEYBOARD_ACTIONS else None)
    )

    if not resolved:
        return (
            f"Unknown action: '{action}'. "
            f"Try: {', '.join(sorted(_KEYBOARD_ACTIONS)[:15])}…"
        )

    combo, desc = _KEYBOARD_ACTIONS[resolved]

    if not request_permission(
        f"Keyboard action: {resolved} ({' + '.join(combo)})",
        RiskLevel.MEDIUM,
        category="automation",
        always_allow_key=f"automation::keyboard::{resolved}",
    ):
        return f"Cancelled — keyboard action '{action}' not approved."

    logger.info(f"[Automation] Key action: {resolved} → {combo}")
    try:
        pyautogui.press(combo[0]) if len(combo) == 1 else pyautogui.hotkey(*combo)
        time.sleep(0.15)
        return desc
    except pyautogui.FailSafeException:
        return "Aborted — mouse moved to corner (fail-safe)."
    except Exception as e:
        return f"Error executing '{action}': {e}"


# ═══════════════════════════════════════════════════════════
#  SECTION 6 — Window focus commands
# ═══════════════════════════════════════════════════════════

def focus_window(title_fragment: str) -> str:
    """Bring any open window to the foreground by title fragment."""
    if _focus_and_click(title_fragment, retries=5, delay=0.3):
        return f"Focused window: '{title_fragment}'."
    return f"Could not find a window matching '{title_fragment}'."


def list_open_windows() -> str:
    """Return titles of all visible windows."""
    titles: list[str] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
    def _cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                title = buf.value.strip()
                if title:
                    titles.append(title)
        return True

    user32.EnumWindows(_cb, 0)
    if not titles:
        return "No visible windows found."
    return "Open windows:\n" + "\n".join(f"• {t}" for t in titles[:20])


# ═══════════════════════════════════════════════════════════
#  SECTION 7 — Screenshot
# ═══════════════════════════════════════════════════════════

def take_screenshot_auto(save_path: Optional[str] = None) -> str:
    """Take a full-screen screenshot via PyAutoGUI."""
    from datetime import datetime
    from pathlib import Path
    ts    = datetime.now().strftime("%Y%m%d_%H%M%S")
    fname = f"jarvis_screenshot_{ts}.png"
    dest  = Path(save_path) if save_path else Path.home() / "Pictures" / fname
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        img = pyautogui.screenshot()
        img.save(str(dest))
        logger.info(f"[Automation] Screenshot: {dest.resolve()}")
        return f"Screenshot saved to {dest.resolve()}."
    except pyautogui.FailSafeException:
        return "Aborted — fail-safe triggered."
    except Exception as e:
        return f"Screenshot failed: {e}"


def take_region_screenshot(x: int, y: int, w: int, h: int) -> str:
    """Screenshot a specific region of the screen."""
    from datetime import datetime
    from pathlib import Path
    ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = Path.home() / "Pictures" / f"jarvis_region_{ts}.png"
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        img = pyautogui.screenshot(region=(x, y, w, h))
        img.save(str(dest))
        return f"Region screenshot ({x},{y},{w},{h}) saved to {dest.resolve()}."
    except Exception as e:
        return f"Region screenshot failed: {e}"


# ═══════════════════════════════════════════════════════════
#  SECTION 8 — Calculator automation
# ═══════════════════════════════════════════════════════════

_CALC_KEY_MAP: dict[str, str] = {
    "0":"0","1":"1","2":"2","3":"3","4":"4",
    "5":"5","6":"6","7":"7","8":"8","9":"9",
    "+":"+", "-":"-", "*":"*", "/":"/", "=":"=",
    "%":"%", ".": ".",
    "plus":"+", "minus":"-", "subtract":"-",
    "times":"*", "multiplied":"*", "multiply":"*", "x":"*",
    "divided":"/", "divide":"/", "over":"/",
    "equals":"=", "equal":"=",
    "percent":"%", "point":".", "decimal":".", "dot":".",
}
# frozenset gives O(1) lookup vs O(n) for a plain set literal
_STOP_WORDS: frozenset[str] = frozenset({"by","and","then","the","a","an","of","into"})


def _tokenise(expression: str) -> list[str]:
    """
    Convert a spoken expression into Calculator key presses.
    Optimised: splits the string only ONCE (was splitting twice per iteration).
    """
    tokens: list[str] = []
    words = expression.lower().split()   # single split — O(n) once
    for word in words:
        word = word.rstrip(".,!?")
        if word in _STOP_WORDS:          # O(1) frozenset lookup
            continue
        mapped = _CALC_KEY_MAP.get(word)
        if mapped:
            tokens.append(mapped)
        else:
            for ch in word:
                mapped_ch = _CALC_KEY_MAP.get(ch)
                if mapped_ch:
                    tokens.append(mapped_ch)
    return tokens


def perform_calculator_operation(expression: str) -> str:
    if not expression.strip():
        return "Please provide a math expression."
    if not _focus_and_click("Calculator"):
        return "Could not focus Calculator. Please open it and try again."
    pyautogui.press("escape")
    time.sleep(0.15)
    pyautogui.press("delete")
    time.sleep(0.15)
    tokens = _tokenise(expression)
    if not tokens:
        return f"Could not parse: '{expression}'"
    try:
        for key in tokens:
            pyautogui.press(key)
            time.sleep(0.12)
        if tokens[-1] != "=":
            pyautogui.press("=")
    except pyautogui.FailSafeException:
        return "Aborted — fail-safe triggered."
    return f"Typed '{expression}' into Calculator."


# ═══════════════════════════════════════════════════════════
#  SECTION 9 — VS Code automation
# ═══════════════════════════════════════════════════════════

_CODE_TEMPLATES: dict[str, str] = {
    "python": (
        "# Python script generated by JARVIS\n\n"
        "def main():\n    print('Hello from JARVIS!')\n\n\n"
        "if __name__ == '__main__':\n    main()\n"
    ),
    "javascript": (
        "// JavaScript generated by JARVIS\n\n"
        "function main() {\n    console.log('Hello from JARVIS!');\n}\n\nmain();\n"
    ),
    "html": (
        "<!DOCTYPE html>\n<html lang='en'>\n<head>\n"
        "    <meta charset='UTF-8'>\n    <title>JARVIS Page</title>\n</head>\n"
        "<body>\n    <h1>Hello from JARVIS!</h1>\n</body>\n</html>\n"
    ),
    "default": "# Generated by JARVIS\n# Add your code here\n",
}


def write_code_in_editor(text: str, language: str = "python") -> str:
    lang = language.lower().strip()
    if not text or text.strip().lower() in _CODE_TEMPLATES:
        key  = text.strip().lower() if text.strip().lower() in _CODE_TEMPLATES else lang
        text = _CODE_TEMPLATES.get(key, _CODE_TEMPLATES["default"])
    if not _focus_and_click("Visual Studio Code"):
        return "Could not focus VS Code. Please open it and try again."
    pyautogui.hotkey("ctrl", "n")
    time.sleep(1.5)
    hwnds = _enum_windows("Visual Studio Code")
    if hwnds:
        cx, cy = _get_window_center(hwnds[0])
        pyautogui.click(cx, cy)
        time.sleep(0.4)
    try:
        _type_multiline(text)
    except pyautogui.FailSafeException:
        return "Aborted — fail-safe triggered."
    return f"Typed a {lang} script into VS Code."


# ═══════════════════════════════════════════════════════════
#  SECTION 10 — Open-then-Act helpers
# ═══════════════════════════════════════════════════════════

def open_calculator_and_compute(expression: str) -> str:
    from commands.system_commands import open_application
    open_application("calculator")
    logger.info(f"[Automation] Waiting {_CALC_LAUNCH_WAIT}s for Calculator…")
    time.sleep(_CALC_LAUNCH_WAIT)
    return perform_calculator_operation(expression)


def open_vscode_and_write(text: str, language: str = "python") -> str:
    from commands.system_commands import open_application
    open_application("vs code")
    logger.info(f"[Automation] Waiting {_VSCODE_LAUNCH_WAIT}s for VS Code…")
    time.sleep(_VSCODE_LAUNCH_WAIT)
    return write_code_in_editor(text, language=language)


def open_app_and_type(app_name: str, text_to_type: str, wait: float = _APP_LAUNCH_WAIT) -> str:
    """Open any application then type text into it."""
    from commands.system_commands import open_application
    open_application(app_name)
    logger.info(f"[Automation] Waiting {wait}s for '{app_name}'…")
    time.sleep(wait)
    if not _focus_and_click(app_name, retries=8, delay=0.5):
        return f"Could not focus '{app_name}' after opening."
    try:
        _type_multiline(text_to_type)
        return f"Typed into {app_name}: {text_to_type[:50]}{'…' if len(text_to_type)>50 else ''}"
    except pyautogui.FailSafeException:
        return "Aborted — fail-safe triggered."


def open_app_and_press_key(app_name: str, key: str, wait: float = _APP_LAUNCH_WAIT) -> str:
    """Open an app and press a key in it."""
    from commands.system_commands import open_application
    open_application(app_name)
    time.sleep(wait)
    if not _focus_and_click(app_name, retries=8, delay=0.5):
        return f"Could not focus '{app_name}'."
    return press_key(key)
