"""
JARVIS – App Workflow Engine
=============================
Step-by-step automation workflows for specific apps.
JARVIS uses these to carry out goals end-to-end without
the user needing to specify HOW — only WHAT.

Each workflow is a function that:
  1. Opens/focuses the app
  2. Navigates to the right screen
  3. Performs the action (search contact, type message, send, etc.)
  4. Returns a result string

Supported workflows:
  • WhatsApp (Desktop)      — message, call
  • Telegram (Desktop)      — message
  • Gmail / Outlook         — compose email
  • Spotify                 — play song/artist/playlist
  • YouTube                 — search and play
  • Google Maps             — navigate to location
  • VS Code                 — open project / new file
  • Calculator              — compute expression
  • File Explorer           — navigate to folder
  • Browser                 — open URL / search
  • Windows Settings        — open specific setting
  • System                  — volume, screenshot, lock etc.
"""

from __future__ import annotations

import subprocess
import time
from pathlib import Path
from typing import Optional

import pyautogui

from utils.helpers import logger
from core.permissions import request_permission, RiskLevel

# ── PyAutoGUI safety ──────────────────────────────────────
pyautogui.FAILSAFE = True
pyautogui.PAUSE    = 0.05

# ── Win32 window helpers ──────────────────────────────────
import ctypes
import ctypes.wintypes

_user32 = ctypes.windll.user32


def _find_window(fragment: str) -> Optional[int]:
    fragment = fragment.lower()
    found: list[int] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
    def _cb(hwnd, _):
        if _user32.IsWindowVisible(hwnd):
            length = _user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                _user32.GetWindowTextW(hwnd, buf, length + 1)
                if fragment in buf.value.lower():
                    found.append(hwnd)
        return True

    _user32.EnumWindows(_cb, 0)
    return found[0] if found else None


def _focus_window(hwnd: int) -> None:
    _user32.ShowWindow(hwnd, 9)   # SW_RESTORE
    time.sleep(0.3)
    _user32.SetForegroundWindow(hwnd)
    time.sleep(0.5)


def _bring_app_to_front(title_fragment: str, retries: int = 10, delay: float = 0.5) -> bool:
    for _ in range(retries):
        hwnd = _find_window(title_fragment)
        if hwnd:
            _focus_window(hwnd)
            return True
        time.sleep(delay)
    return False


def _launch_and_wait(cmd: str, title_fragment: str, wait: float = 3.0) -> bool:
    """Launch an app by command and wait for its window to appear."""
    subprocess.Popen(f'start "" "{cmd}"', shell=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(wait)
    return _bring_app_to_front(title_fragment)


def _type_text(text: str, delay: float = 0.04) -> None:
    """Type text character by character to handle unicode."""
    import pyperclip  # type: ignore
    try:
        pyperclip.copy(text)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.2)
    except Exception:
        # fallback: typewrite (ASCII only)
        pyautogui.typewrite(text[:100], interval=delay)


def _clear_and_type(text: str) -> None:
    pyautogui.hotkey("ctrl", "a")
    time.sleep(0.1)
    pyautogui.press("delete")
    time.sleep(0.1)
    _type_text(text)


# ═══════════════════════════════════════════════════════════
#  WHATSAPP WORKFLOW
# ═══════════════════════════════════════════════════════════

def whatsapp_send_message(contact_name: str, message: str) -> str:
    """
    Open WhatsApp Desktop, search for contact, and send a message.
    Works with both WhatsApp Desktop (Store) and WhatsApp Web.
    """
    logger.info(f"[Workflow] WhatsApp → {contact_name}: {message[:40]}")

    # Try WhatsApp Desktop first, then WhatsApp Web
    if not _bring_app_to_front("WhatsApp", retries=3, delay=0.5):
        # Try launching WhatsApp (Windows Store app)
        subprocess.Popen("start whatsapp:", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(4)
        if not _bring_app_to_front("WhatsApp", retries=8, delay=0.8):
            # Fallback to WhatsApp Web
            import webbrowser
            webbrowser.open(f"https://web.whatsapp.com")
            return (f"I opened WhatsApp Web. Please manually find {contact_name} "
                    f"and send: '{message}'")

    time.sleep(0.5)

    # Press Ctrl+F or Ctrl+K to open new chat / search
    pyautogui.hotkey("ctrl", "f")
    time.sleep(0.8)

    # Type contact name
    _type_text(contact_name)
    time.sleep(1.5)

    # Press Enter to open the first result
    pyautogui.press("enter")
    time.sleep(0.8)

    # Now type the message in the chat box
    # Click roughly where the message input would be (bottom of window)
    hwnd = _find_window("WhatsApp")
    if hwnd:
        rect = ctypes.wintypes.RECT()
        _user32.GetWindowRect(hwnd, ctypes.byref(rect))
        msg_x = (rect.left + rect.right) // 2
        msg_y = rect.bottom - 60
        pyautogui.click(msg_x, msg_y)
        time.sleep(0.4)

    _type_text(message)
    time.sleep(0.3)
    pyautogui.press("enter")
    time.sleep(0.3)

    logger.info(f"[Workflow] WhatsApp message sent to {contact_name}")
    return f"Message sent to {contact_name} on WhatsApp: \"{message[:60]}\""


def whatsapp_call(contact_name: str, video: bool = False) -> str:
    """Open WhatsApp and initiate a voice/video call."""
    if not _bring_app_to_front("WhatsApp", retries=3, delay=0.5):
        subprocess.Popen("start whatsapp:", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(4)
        if not _bring_app_to_front("WhatsApp", retries=8, delay=0.8):
            return f"Could not open WhatsApp to call {contact_name}."

    pyautogui.hotkey("ctrl", "f")
    time.sleep(0.8)
    _type_text(contact_name)
    time.sleep(1.5)
    pyautogui.press("enter")
    time.sleep(1.0)

    call_type = "video" if video else "voice"
    return (f"Opened WhatsApp chat with {contact_name}. "
            f"Please click the {call_type} call button to start the call.")


# ═══════════════════════════════════════════════════════════
#  TELEGRAM WORKFLOW
# ═══════════════════════════════════════════════════════════

def telegram_send_message(contact_name: str, message: str) -> str:
    """Open Telegram Desktop, find contact, and send a message."""
    logger.info(f"[Workflow] Telegram → {contact_name}: {message[:40]}")

    if not _bring_app_to_front("Telegram", retries=3, delay=0.5):
        subprocess.Popen('start "" "telegram"', shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(4)
        if not _bring_app_to_front("Telegram", retries=8, delay=0.8):
            return f"Could not open Telegram. Is it installed?"

    time.sleep(0.5)
    # Ctrl+K = search in Telegram
    pyautogui.hotkey("ctrl", "k")
    time.sleep(0.7)
    _type_text(contact_name)
    time.sleep(1.2)
    pyautogui.press("enter")
    time.sleep(0.8)

    # Type message
    _type_text(message)
    time.sleep(0.3)
    pyautogui.press("enter")
    time.sleep(0.3)

    return f"Message sent to {contact_name} on Telegram: \"{message[:60]}\""


# ═══════════════════════════════════════════════════════════
#  EMAIL WORKFLOW
# ═══════════════════════════════════════════════════════════

def gmail_compose(to: str, subject: str, body: str) -> str:
    """Open Gmail compose window in browser."""
    import webbrowser, urllib.parse
    params = urllib.parse.urlencode({
        "to": to,
        "su": subject,
        "body": body,
    })
    webbrowser.open(f"https://mail.google.com/mail/?view=cm&fs=1&{params}")
    return f"Opened Gmail compose window to {to} with subject '{subject}'."


def outlook_compose(to: str, subject: str, body: str) -> str:
    """Open Outlook compose window."""
    if _bring_app_to_front("Outlook", retries=3, delay=0.5):
        pyautogui.hotkey("ctrl", "n")
        time.sleep(1.5)
        _type_text(to)
        pyautogui.press("tab")
        time.sleep(0.3)
        _type_text(subject)
        pyautogui.press("tab")
        time.sleep(0.3)
        _type_text(body)
        return f"Outlook compose window ready for {to}."
    # Fallback to mailto:
    import webbrowser, urllib.parse
    webbrowser.open(f"mailto:{to}?subject={urllib.parse.quote(subject)}&body={urllib.parse.quote(body)}")
    return f"Opened mail client to compose email to {to}."


# ═══════════════════════════════════════════════════════════
#  SPOTIFY WORKFLOW
# ═══════════════════════════════════════════════════════════

def spotify_play(query: str) -> str:
    """Open Spotify and search for a song/artist/playlist."""
    if not _bring_app_to_front("Spotify", retries=3, delay=0.5):
        subprocess.Popen("start spotify:", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(5)
        if not _bring_app_to_front("Spotify", retries=8, delay=0.8):
            # Open in browser
            import webbrowser, urllib.parse
            webbrowser.open(f"https://open.spotify.com/search/{urllib.parse.quote(query)}")
            return f"Opened Spotify Web for '{query}'."

    # Ctrl+L = search bar in Spotify
    pyautogui.hotkey("ctrl", "l")
    time.sleep(0.6)
    _clear_and_type(query)
    time.sleep(0.4)
    pyautogui.press("enter")
    time.sleep(1.0)

    return f"Searching Spotify for '{query}'."


# ═══════════════════════════════════════════════════════════
#  YOUTUBE WORKFLOW
# ═══════════════════════════════════════════════════════════

def youtube_play(query: str) -> str:
    """Search YouTube for a video and open it in browser."""
    import webbrowser, urllib.parse
    url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(query)}"
    webbrowser.open(url)
    return f"Opened YouTube search for '{query}'."


# ═══════════════════════════════════════════════════════════
#  GOOGLE MAPS / NAVIGATION
# ═══════════════════════════════════════════════════════════

def navigate_to(destination: str, origin: str = "") -> str:
    """Open Google Maps with directions."""
    import webbrowser, urllib.parse
    if origin:
        url = (f"https://www.google.com/maps/dir/"
               f"{urllib.parse.quote_plus(origin)}/"
               f"{urllib.parse.quote_plus(destination)}")
    else:
        url = f"https://www.google.com/maps/search/{urllib.parse.quote_plus(destination)}"
    webbrowser.open(url)
    return f"Opened Google Maps for '{destination}'."


# ═══════════════════════════════════════════════════════════
#  REMINDER / ALARM
# ═══════════════════════════════════════════════════════════

def set_reminder(title: str, time_str: str) -> str:
    """Open Windows Clock / Alarms app."""
    subprocess.Popen("start ms-clock:", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return f"Opened Windows Clock. Please set your reminder: '{title}' at {time_str}."


# ═══════════════════════════════════════════════════════════
#  VS CODE WORKFLOW
# ═══════════════════════════════════════════════════════════

def vscode_open_project(path: str) -> str:
    """Open a folder/project in VS Code."""
    p = Path(path).expanduser()
    if not p.exists():
        return f"Path not found: {path}"
    subprocess.Popen(["code", str(p)], shell=True)
    return f"Opening VS Code with: {p}"


# ═══════════════════════════════════════════════════════════
#  FILE EXPLORER
# ═══════════════════════════════════════════════════════════

def open_folder(path: str) -> str:
    """Open a folder in Windows File Explorer."""
    p = Path(path).expanduser()
    if not p.exists():
        return f"Folder not found: {path}"
    subprocess.Popen(["explorer", str(p)])
    return f"Opened folder: {p}"


# ═══════════════════════════════════════════════════════════
#  INSTAGRAM DM  (Web)
# ═══════════════════════════════════════════════════════════

def instagram_dm(username: str, message: str) -> str:
    """Open Instagram DMs in browser (automation limited by IG policy)."""
    import webbrowser
    webbrowser.open(f"https://www.instagram.com/direct/t/{username}/")
    return (f"Opened Instagram DMs for @{username}. "
            f"Please type your message: '{message[:60]}'")


# ═══════════════════════════════════════════════════════════
#  DISCORD
# ═══════════════════════════════════════════════════════════

def discord_message(contact_name: str, message: str) -> str:
    """Open Discord and navigate to DMs (best effort)."""
    if not _bring_app_to_front("Discord", retries=3, delay=0.5):
        subprocess.Popen("start discord:", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(5)
        if not _bring_app_to_front("Discord", retries=8, delay=0.8):
            return "Could not open Discord. Is it installed?"

    # Ctrl+K to open quick switcher
    pyautogui.hotkey("ctrl", "k")
    time.sleep(0.6)
    _type_text(contact_name)
    time.sleep(1.0)
    pyautogui.press("enter")
    time.sleep(0.6)
    _type_text(message)
    time.sleep(0.3)
    pyautogui.press("enter")
    return f"Message sent to {contact_name} on Discord."


# ═══════════════════════════════════════════════════════════
#  GOOGLE SEARCH (with smart query)
# ═══════════════════════════════════════════════════════════

def google_search(query: str) -> str:
    import webbrowser, urllib.parse
    webbrowser.open(f"https://www.google.com/search?q={urllib.parse.quote_plus(query)}")
    return f"Searching Google for: '{query}'"


def wikipedia_search(query: str) -> str:
    import webbrowser, urllib.parse
    webbrowser.open(f"https://en.wikipedia.org/wiki/Special:Search?search={urllib.parse.quote_plus(query)}")
    return f"Opened Wikipedia for: '{query}'"


# ═══════════════════════════════════════════════════════════
#  REGISTRY — maps app names to workflow functions
# ═══════════════════════════════════════════════════════════

MESSAGING_WORKFLOWS: dict[str, callable] = {
    "whatsapp":  whatsapp_send_message,
    "telegram":  telegram_send_message,
    "discord":   discord_message,
    "instagram": lambda name, msg: instagram_dm(name, msg),
}

CALL_WORKFLOWS: dict[str, callable] = {
    "whatsapp": whatsapp_call,
}

MUSIC_WORKFLOWS: dict[str, callable] = {
    "spotify": spotify_play,
    "youtube": youtube_play,
}
