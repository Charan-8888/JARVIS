"""
JARVIS – Plugin Hot-Reload Watcher
Watches the plugins/ directory for file changes and automatically
reloads modified plugins without restarting JARVIS.

Usage:
    from plugins.watcher import PluginWatcher
    watcher = PluginWatcher()
    watcher.start()    # begins watching in a background thread
    watcher.stop()     # stops the watcher

Requirements:
    pip install watchdog
    (falls back to polling if watchdog is not available)
"""

from __future__ import annotations

import importlib
import sys
import threading
import time
from pathlib import Path
from typing import Optional

from utils.helpers import logger

_PLUGINS_DIR = Path(__file__).resolve().parent

# ── Watchdog import (optional) ────────────────────────────
try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler, FileModifiedEvent, FileCreatedEvent
    _WATCHDOG_OK = True
except ImportError:
    _WATCHDOG_OK = False
    logger.debug("[Watcher] watchdog not installed; using polling fallback. "
                 "Install with: pip install watchdog")


# ── Watchdog handler ──────────────────────────────────────

if _WATCHDOG_OK:
    class _PluginEventHandler(FileSystemEventHandler):
        def __init__(self, reload_fn):
            super().__init__()
            self._reload = reload_fn

        def on_modified(self, event):
            if not event.is_directory and event.src_path.endswith(".py"):
                self._reload(Path(event.src_path))

        def on_created(self, event):
            if not event.is_directory and event.src_path.endswith(".py"):
                self._reload(Path(event.src_path))


# ── Watcher ───────────────────────────────────────────────

class PluginWatcher:
    """
    Watches plugins/ for .py file changes and reloads them live.

    Supports two backends:
        1. watchdog (inotify/FSEvents/ReadDirectoryChanges) — preferred
        2. Polling fallback (checks mtime every `poll_interval` seconds)
    """

    def __init__(self, poll_interval: float = 2.0) -> None:
        self._poll_interval = poll_interval
        self._stop_event    = threading.Event()
        self._thread:  Optional[threading.Thread]  = None
        self._observer: Optional[object]            = None
        self._mtimes: dict[Path, float]             = {}

    # ── Public ────────────────────────────────────────────

    def start(self) -> None:
        """Start the watcher in a background thread."""
        self._stop_event.clear()
        if _WATCHDOG_OK:
            self._start_watchdog()
        else:
            self._start_polling()
        logger.info("[Watcher] Plugin hot-reload watcher started.")

    def stop(self) -> None:
        """Stop the watcher."""
        self._stop_event.set()
        if self._observer:
            self._observer.stop()
            self._observer.join(timeout=3)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3)
        logger.info("[Watcher] Plugin hot-reload watcher stopped.")

    # ── Watchdog backend ──────────────────────────────────

    def _start_watchdog(self) -> None:
        handler      = _PluginEventHandler(self._reload_plugin)
        observer     = Observer()
        observer.schedule(handler, str(_PLUGINS_DIR), recursive=False)
        observer.start()
        self._observer = observer

    # ── Polling backend ───────────────────────────────────

    def _start_polling(self) -> None:
        # Seed initial mtimes
        for p in _PLUGINS_DIR.glob("*.py"):
            self._mtimes[p] = p.stat().st_mtime

        self._thread = threading.Thread(
            target=self._poll_loop, daemon=True, name="PluginWatcher"
        )
        self._thread.start()

    def _poll_loop(self) -> None:
        while not self._stop_event.is_set():
            for p in _PLUGINS_DIR.glob("*.py"):
                if p.name.startswith("_"):
                    continue
                try:
                    mtime = p.stat().st_mtime
                except OSError:
                    continue
                if self._mtimes.get(p) != mtime:
                    self._mtimes[p] = mtime
                    self._reload_plugin(p)
            self._stop_event.wait(self._poll_interval)

    # ── Reload ────────────────────────────────────────────

    def _reload_plugin(self, path: Path) -> None:
        """Reload (or load) a single plugin module."""
        if path.name.startswith("_"):
            return   # skip __init__.py, __pycache__, etc.

        module_name = f"plugins.{path.stem}"
        try:
            if module_name in sys.modules:
                mod = sys.modules[module_name]
                # Remove its registered handlers before reload
                self._unregister_plugin(path.stem)
                importlib.reload(mod)
                logger.info(f"[Watcher] Reloaded plugin: {module_name}")
            else:
                importlib.import_module(module_name)
                logger.info(f"[Watcher] Loaded new plugin: {module_name}")
        except Exception as exc:
            logger.error(f"[Watcher] Failed to reload {module_name}: {exc}")

    @staticmethod
    def _unregister_plugin(stem: str) -> None:
        """Remove all registry entries belonging to this plugin module."""
        from plugins import _REGISTRY
        before = len(_REGISTRY)
        # Handlers whose __module__ matches the plugin being reloaded
        module_name = f"plugins.{stem}"
        to_remove = [
            entry for entry in _REGISTRY
            if getattr(entry.handler, "__module__", "") == module_name
        ]
        for entry in to_remove:
            _REGISTRY.remove(entry)
        removed = before - len(_REGISTRY)
        if removed:
            logger.debug(f"[Watcher] Unregistered {removed} handler(s) for '{stem}'")
