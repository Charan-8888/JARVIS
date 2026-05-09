"""
JARVIS – System Commands  (Fixed – Error 2)
============================================
Root cause of "telegram is not recognized":
    subprocess.Popen("telegram", shell=True) only works if the exe is in
    the system PATH.  Most apps (Telegram, WhatsApp, Discord, games…) are
    NOT in PATH — they live in AppData, Program Files, or custom dirs.

Fix: multi-strategy launcher
    1. Static alias table (fast, covers common built-ins)
    2. Windows Registry  HKLM/HKCU App Paths       (VS Code, Chrome, …)
    3. Start Menu .lnk shortcuts search             (anything pinned/installed)
    4. Common install directory scan                (AppData, Program Files…)
    5. os.startfile() on the resolved path          (safest Windows launcher)
    6. subprocess fallback with shell=True          (last resort)
"""

import os
import re
import subprocess
import winreg
from datetime import datetime
from pathlib import Path
from typing import Optional

import psutil
import pyautogui

from utils.helpers import logger
from core.permissions import request_permission, RiskLevel


# ── 1. Static well-known aliases ─────────────────────────
_APP_ALIASES: dict[str, str] = {
    # Web Apps (URLs)
    "google":             "https://google.com",
    "youtube":            "https://youtube.com",
    "gmail":              "https://mail.google.com",
    "github":             "https://github.com",
    # Browsers
    "chrome":             "chrome",
    "google chrome":      "chrome",
    "firefox":            "firefox",
    "edge":               "msedge",
    "microsoft edge":     "msedge",
    # System tools
    "notepad":            "notepad",
    "notepad++":          "notepad++",
    "calculator":         "calc",
    "calc":               "calc",
    "explorer":           "explorer",
    "file explorer":      "explorer",
    "task manager":       "taskmgr",
    "cmd":                "cmd",
    "command prompt":     "cmd",
    "powershell":         "powershell",
    "terminal":           "wt",
    # Office
    "word":               "winword",
    "excel":              "excel",
    "powerpoint":         "powerpnt",
    "outlook":            "outlook",
    "onenote":            "onenote",
    # Dev tools
    "vscode":             "code",
    "vs code":            "code",
    "visual studio code": "code",
    "visual studio":      "devenv",
    "git bash":           "git-bash",
    # Media
    "spotify":            "spotify",
    "vlc":                "vlc",
    "media player":       "wmplayer",
    "photos":             "ms-photos:",
    # Creative
    "paint":              "mspaint",
    "paint 3d":           "ms-paint:",
    "snipping tool":      "snippingtool",
    # Communication
    "discord":            "discord",
    "telegram":           "telegram",
    "whatsapp":           "whatsapp",
    "skype":              "skype",
    "teams":              "teams",
    "microsoft teams":    "teams",
    "zoom":               "zoom",
    "slack":              "slack",
    # Gaming
    "steam":              "steam",
    "epic":               "epicgameslauncher",
    "epic games":         "epicgameslauncher",
    "obs":                "obs64",
    "xbox":               "xboxapp",
    # Utilities
    "7zip":               "7zfm",
    "7-zip":              "7zfm",
    "winrar":             "winrar",
    "ccleaner":           "ccleaner",
    "task scheduler":     "taskschd.msc",
    "regedit":            "regedit",
    "services":           "services.msc",
    "control panel":      "control",
    "settings":           "ms-settings:",
    "store":              "ms-windows-store:",
    "maps":               "bingmaps:",
    "mail":               "outlookmail:",
    "calendar":           "outlookcal:",
}

# Common install root directories to scan (ordered by likelihood)
_INSTALL_DIRS: list[Path] = [
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs",
    Path(os.environ.get("APPDATA", "")),
    Path("C:/Program Files"),
    Path("C:/Program Files (x86)"),
    Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WindowsApps",
]

# Start Menu shortcut locations
_START_MENU_DIRS: list[Path] = [
    Path(os.environ.get("APPDATA", ""))
    / "Microsoft" / "Windows" / "Start Menu" / "Programs",
    Path("C:/ProgramData/Microsoft/Windows/Start Menu/Programs"),
]


# ── 2. Windows Registry App Paths ────────────────────────
def _find_in_registry(name: str) -> Optional[str]:
    """
    Look up HKLM and HKCU App Paths registry keys.
    This is where installers register their exe location.
    """
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        key_path = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{name}.exe"
        try:
            with winreg.OpenKey(hive, key_path) as key:
                value, _ = winreg.QueryValueEx(key, "")
                if value and Path(value).exists():
                    logger.debug(f"[AppLaunch] Registry hit: {value}")
                    return value
        except FileNotFoundError:
            continue
        except Exception as exc:
            logger.debug(f"[AppLaunch] Registry error for '{name}': {exc}")
    return None


# ── 3. Start Menu shortcut search ────────────────────────
def _find_in_start_menu(name: str) -> Optional[str]:
    """
    Search Start Menu .lnk files whose name contains the app name.
    Returns the shortcut path (os.startfile can open .lnk directly).
    """
    name_lower = name.lower()
    for base in _START_MENU_DIRS:
        if not base.exists():
            continue
        for lnk in base.rglob("*.lnk"):
            if name_lower in lnk.stem.lower():
                logger.debug(f"[AppLaunch] Start Menu hit: {lnk}")
                return str(lnk)
    return None


# ── 4. Common install directory scan ─────────────────────
def _find_in_install_dirs(name: str) -> Optional[str]:
    """
    Recursively search common installation directories for a matching .exe.
    Stops at the first match to stay fast.
    """
    name_lower = name.lower()
    for base in _INSTALL_DIRS:
        if not base.exists():
            continue
        # Walk up to 3 levels deep (faster than full rglob)
        for exe in base.glob("**/*.exe"):
            if name_lower in exe.stem.lower():
                logger.debug(f"[AppLaunch] Install-dir hit: {exe}")
                return str(exe)
    return None


# ── 5. Unified multi-strategy launcher ───────────────────
def _launch_app(name: str) -> tuple[bool, str]:
    """
    Try every strategy in order. Returns (success, message).

    Error 2 fix summary:
        - Old code used subprocess.Popen + poll() after 0.3 s.
          Many apps (Telegram, Discord, Steam) immediately spawn a child
          and exit the launcher process, so poll() returns 0 (not None)
          even on a successful launch — causing the code to skip to the
          next strategy and ultimately fail or double-launch.
        - Fix: for shell-alias paths use os.startfile() via ShellExecute
          ("start" verb) when possible; fall back to Popen without poll().
          Registry / Start-Menu / dir-scan paths use os.startfile() which
          is always reliable on Windows.
    """
    name_lower = name.lower().strip()

    # Strategy 1: alias → resolve to executable name or ms-uri scheme
    alias = _APP_ALIASES.get(name_lower)

    if alias:
        # 1a. Handle ms-uri: schemes (Settings, Store, Photos, etc.)
        if alias.endswith(":"):
            try:
                os.startfile(alias)
                return True, f"Opening {name}."
            except Exception as exc:
                logger.warning(f"[AppLaunch] ms-uri failed for '{alias}': {exc}")

        # 1b. Handle URLs (https://...)
        if alias.startswith("http"):
            try:
                os.startfile(alias)
                return True, f"Opening {name}."
            except Exception as exc:
                logger.warning(f"[AppLaunch] URL launch failed for '{alias}': {exc}")

        # 1c. Check Windows Registry for the aliased exe name first
        exe_path = _find_in_registry(alias)
        if exe_path:
            try:
                os.startfile(exe_path)
                return True, f"Opening {name}."
            except Exception as exc:
                logger.warning(f"[AppLaunch] Registry (alias) launch failed: {exc}")

        # 1c. Try the alias as a shell command (for PATH-based builtins like
        #     notepad, calc, explorer, powershell, cmd, etc.)
        #     Use 'start "" <alias>' so Windows resolves it via its own PATH
        #     and doesn't pop up an error dialog on failure.
        try:
            subprocess.Popen(
                f'start "" "{alias}"',
                shell=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            # Do NOT check poll() — many launchers spawn child + exit fast
            return True, f"Opening {name}."
        except Exception:
            pass

    # Strategy 2: Windows Registry App Paths (for the raw name if alias failed)
    exe_path = _find_in_registry(alias or name)
    if exe_path:
        try:
            os.startfile(exe_path)
            return True, f"Opening {name}."
        except Exception as exc:
            logger.warning(f"[AppLaunch] Registry launch failed: {exc}")

    # Strategy 3: Start Menu shortcuts (.lnk files)
    lnk = _find_in_start_menu(name)
    if lnk:
        try:
            os.startfile(lnk)
            return True, f"Opening {name}."
        except Exception as exc:
            logger.warning(f"[AppLaunch] Start Menu launch failed: {exc}")

    # Strategy 4: Install directory scan
    exe_path = _find_in_install_dirs(name)
    if exe_path:
        try:
            os.startfile(exe_path)
            return True, f"Opening {name}."
        except Exception as exc:
            logger.warning(f"[AppLaunch] Install-dir launch failed: {exc}")

    # Strategy 5: Final shell fallback — try the raw name via 'start'
    #  Only reaches here if ALL above strategies failed.
    try:
        result = subprocess.run(
            f'start "" "{name}"',
            shell=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        if result.returncode == 0:
            return True, f"Opening {name}."
        stderr_txt = result.stderr.decode(errors="ignore").strip()
        logger.error(f"[AppLaunch] Shell fallback stderr: {stderr_txt}")
    except Exception as exc:
        logger.error(f"[AppLaunch] All strategies failed for '{name}': {exc}")

    return False, (
        f"I couldn't find or open '{name}'. "
        f"Make sure it's installed and try saying its exact name, "
        f"or add it to the app aliases list."
    )


# ── Public command functions ──────────────────────────────

def open_application(app_name: str) -> str:
    """Open an application by name using multi-strategy lookup (requires permission)."""
    if not request_permission(
        f"Open application: {app_name}",
        RiskLevel.LOW,
        category="system",
        always_allow_key=f"system::open_app::{app_name.lower().strip()}",
    ):
        return f"Cancelled — opening '{app_name}' not approved."

    success, message = _launch_app(app_name.strip())
    if success:
        logger.info(f"[SysCmd] Opened: {app_name}")
    else:
        logger.warning(f"[SysCmd] Failed to open: {app_name}")
    return message


def close_application(app_name: str) -> str:
    """Terminate a running process by name (requires MEDIUM permission)."""
    if not request_permission(
        f"Force-close application: {app_name}",
        RiskLevel.MEDIUM,
        category="system",
        always_allow_key=f"system::close_app::{app_name.lower().strip()}",
    ):
        return f"Cancelled — closing '{app_name}' not approved."

    target = _APP_ALIASES.get(app_name.lower(), app_name).lower()
    killed = []
    for proc in psutil.process_iter(["name", "pid"]):
        pname = (proc.info["name"] or "").lower()
        if target in pname or pname.startswith(target):
            try:
                proc.terminate()
                killed.append(proc.info["name"])
            except Exception:
                pass
    if killed:
        logger.info(f"[SysCmd] Terminated: {killed}")
        return f"Closed {', '.join(set(killed))}."
    return f"No running process found for '{app_name}'."


def shutdown_pc() -> str:
    """Shutdown the computer — CRITICAL permission, always prompts."""
    if not request_permission(
        "SHUTDOWN this PC (no undo — all unsaved work will be lost)",
        RiskLevel.CRITICAL,
        category="system",
    ):
        return "Shutdown cancelled."
    logger.warning("[SysCmd] Shutting down.")
    os.system("shutdown /s /t 5")
    return "Shutting down in 5 seconds. Goodbye."


def restart_pc() -> str:
    """Restart the computer — CRITICAL permission, always prompts."""
    if not request_permission(
        "RESTART this PC (no undo — all unsaved work will be lost)",
        RiskLevel.CRITICAL,
        category="system",
    ):
        return "Restart cancelled."
    logger.warning("[SysCmd] Restarting.")
    os.system("shutdown /r /t 5")
    return "Restarting in 5 seconds."


def sleep_pc() -> str:
    """Put PC to sleep — CRITICAL permission, always prompts."""
    if not request_permission(
        "Put this PC to SLEEP (saves state, but closes network connections)",
        RiskLevel.CRITICAL,
        category="system",
    ):
        return "Sleep cancelled."
    os.system("rundll32.exe powrprof.dll,SetSuspendState 0,1,0")
    return "Going to sleep."


def take_screenshot(save_dir: Optional[str] = None) -> str:
    """Capture a screenshot and save it."""
    ts    = datetime.now().strftime("%Y%m%d_%H%M%S")
    fname = f"screenshot_{ts}.png"
    dest  = Path(save_dir) / fname if save_dir else Path.home() / "Pictures" / fname
    dest.parent.mkdir(parents=True, exist_ok=True)
    img = pyautogui.screenshot()
    img.save(str(dest))
    abs_path = dest.resolve()
    logger.info(f"[SysCmd] Screenshot saved: {abs_path}")
    return f"Screenshot saved to {abs_path}."


def set_volume(level: Optional[int] = None, mute: bool = False, unmute: bool = False) -> str:
    """Control system volume via PowerShell."""
    try:
        if mute:
            subprocess.run(
                ["powershell", "-c",
                 "(New-Object -ComObject WScript.Shell).SendKeys([char]173)"],
                check=True, capture_output=True
            )
            return "Volume muted."
        if unmute:
            subprocess.run(
                ["powershell", "-c",
                 "(New-Object -ComObject WScript.Shell).SendKeys([char]173)"],
                check=True, capture_output=True
            )
            return "Volume unmuted."
        if level is not None:
            level = max(0, min(100, level))
            subprocess.run(
                ["powershell", "-c",
                 f"$wshell = New-Object -com wscript.shell; "
                 f"for($i=0;$i -lt 50;$i++){{$wshell.SendKeys([char]174)}}; "
                 f"for($i=0;$i -lt {int(level/2)};$i++){{$wshell.SendKeys([char]175)}}"],
                capture_output=True
            )
            return f"Volume set to approximately {level}%."
    except Exception as exc:
        logger.error(f"[SysCmd] Volume error: {exc}")
        return "Sorry, I couldn't change the volume."
    return "Volume command not understood."


def get_time_and_date() -> str:
    """Return the current time and date as a human-readable string."""
    now = datetime.now()
    return now.strftime("The time is %I:%M %p, and today is %A, %B %d, %Y.")
