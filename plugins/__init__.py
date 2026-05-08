"""
JARVIS – Plugin System
Allows custom command plugins to be dropped into the plugins/ folder.
Each plugin is a Python module that registers itself via a decorator.

Creating a plugin:
    1. Create plugins/my_plugin.py
    2. Decorate a handler function with @plugin(name, patterns)
    3. JARVIS auto-discovers and loads it at startup

Example plugin (plugins/weather.py):

    from plugins import plugin

    @plugin(
        name="weather",
        patterns=[r"weather in (.+)", r"what.+weather.+in (.+)"],
        description="Get weather for a city"
    )
    def handle_weather(text: str, match) -> str:
        city = match.group(1).strip()
        return f"Checking weather in {city}... (integrate an API here)"
"""

import re
import importlib
import pkgutil
from pathlib import Path
from typing import Callable, Optional
from dataclasses import dataclass, field

from utils.helpers import logger


# ── Plugin registry ───────────────────────────────────────
@dataclass
class PluginEntry:
    name:             str
    patterns:         list[re.Pattern]  # individual compiled patterns (kept for reference)
    handler:          Callable
    description:      str = ""
    priority:         int  = 50    # lower = checked first
    # Pre-built combined alternation pattern — O(1) match instead of O(R)
    _combined:        Optional[re.Pattern] = field(default=None, repr=False)

    def build_combined(self) -> None:
        """Merge all individual patterns into one alternation regex."""
        alternation = "|".join(f"(?:{p.pattern})" for p in self.patterns)
        self._combined = re.compile(alternation, re.I)


_REGISTRY: list[PluginEntry] = []


def plugin(
    name: str,
    patterns: list[str],
    description: str = "",
    priority: int = 50,
):
    """
    Decorator that registers a function as a JARVIS plugin handler.

    Args:
        name:        Unique plugin identifier.
        patterns:    List of regex strings to match against user input.
        description: Human-readable description shown in plugin list.
        priority:    Check order (lower = earlier). Default 50.
    """
    def decorator(fn: Callable) -> Callable:
        compiled = [re.compile(p, re.I) for p in patterns]
        entry    = PluginEntry(
            name=name,
            patterns=compiled,
            handler=fn,
            description=description,
            priority=priority,
        )
        entry.build_combined()   # pre-build the O(1) combined pattern
        _REGISTRY.append(entry)
        _REGISTRY.sort(key=lambda e: e.priority)
        logger.debug(f"[Plugin] Registered: {name!r} ({len(patterns)} pattern(s))")
        return fn
    return decorator


# ── Plugin loader ─────────────────────────────────────────
_PLUGINS_DIR = Path(__file__).resolve().parent


def load_plugins(watch: bool = False) -> int:
    """
    Auto-discover and import all .py files in the plugins/ directory.
    Returns the number of plugins loaded.

    Args:
        watch: If True, start a hot-reload watcher in a background thread.
               Useful in development; leave False in production.
    """
    _PLUGINS_DIR.mkdir(exist_ok=True)

    # Drop an __init__.py if missing
    init_file = _PLUGINS_DIR / "__init__.py"
    if not init_file.exists():
        init_file.write_text("# JARVIS plugins package\n")

    loaded = 0
    for finder, module_name, _ in pkgutil.iter_modules([str(_PLUGINS_DIR)]):
        full_name = f"plugins.{module_name}"
        # Skip the watcher module itself and any subdirectories
        if module_name in ("watcher", "plugins"):
            continue
        try:
            importlib.import_module(full_name)
            logger.info(f"[Plugin] Loaded: {full_name}")
            loaded += 1
        except Exception as exc:
            logger.error(f"[Plugin] Failed to load {full_name}: {exc}")

    if loaded:
        logger.info(f"[Plugin] {loaded} plugin(s) active.")

    if watch:
        try:
            from plugins.watcher import PluginWatcher
            _watcher = PluginWatcher()
            _watcher.start()
            logger.info("[Plugin] Hot-reload watcher active.")
        except Exception as exc:
            logger.warning(f"[Plugin] Could not start watcher: {exc}")

    return loaded


# ── Plugin dispatcher ─────────────────────────────────────
def dispatch(text: str) -> Optional[str]:
    """
    Try each registered plugin against the user's text.
    Uses a pre-built combined alternation regex per plugin (O(P) total
    instead of O(P×R)), then re-runs individual patterns only to get
    the exact match object needed by the handler.
    Returns the plugin's response string, or None if no plugin matched.
    """
    for entry in _REGISTRY:
        # Fast O(1) pre-check with combined pattern
        if entry._combined and not entry._combined.search(text):
            continue
        # Slow path: find which individual pattern matched (needed for groups)
        for pattern in entry.patterns:
            m = pattern.search(text)
            if m:
                logger.debug(f"[Plugin] Matched: {entry.name!r}")
                try:
                    return entry.handler(text, m)
                except Exception as exc:
                    logger.error(f"[Plugin] Error in {entry.name!r}: {exc}")
                    return f"Plugin '{entry.name}' encountered an error."
    return None


def list_plugins() -> list[dict]:
    """Return a summary of all registered plugins."""
    return [
        {"name": e.name, "description": e.description, "patterns": len(e.patterns)}
        for e in _REGISTRY
    ]
