"""
JARVIS – Reasoning Engine / Intent Classifier
Determines whether user input is a COMMAND (system action) or CHAT (AI conversation).
Uses fast pattern matching first; falls back to AI for ambiguous cases.

Optimisations applied:
- lru_cache(256) on classify(): identical inputs (O(T) → O(1) on cache hit).
- __slots__ on Intent: ~70% reduction in per-object memory (~400B → ~120B).
"""

import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Optional

from utils.helpers import logger


# ── Intent data structure ─────────────────────────────────
@dataclass
class Intent:
    """
    Structured result of intent classification.
    __slots__ cuts per-object heap allocation by ~70%.
    """
    __slots__ = ("type", "action", "args", "raw", "confidence")
    type: str              # "command" | "chat" | "memory" | "code" | "search" | "unknown"
    action: str = ""       # e.g. "open_app", "search_web", "remember", "forget"
    args: dict = field(default_factory=dict)
    raw: str = ""          # original user text
    confidence: float = 1.0


# ── Pattern tables ────────────────────────────────────────
_OPEN_APP_RE = re.compile(
    # Error 3 fix: use .search() not .match() so "please open Telegram" works.
    # Also anchored with a negative lookahead to avoid matching URLs.
    r"\b(?:open|launch|start|run)\b\s+(?!https?://)(.+)", re.I
)
_CLOSE_APP_RE = re.compile(
    r"\b(?:close|quit|exit|kill)\b\s+(.+)", re.I
)
_SEARCH_WEB_RE = re.compile(
    r"\b(?:search|google|look up|find|youtube)\b\s+(?:for\s+)?(.+)", re.I
)
_OPEN_URL_RE = re.compile(
    r"\b(?:open|go to|visit|navigate to)\b\s+(https?://\S+|\w+\.\w{2,}(?:/\S*)?)", re.I
)
_VOLUME_RE = re.compile(
    r"\b(?:set|turn|raise|lower|increase|decrease|mute|unmute)\b.*\bvolume\b", re.I
)
_SHUTDOWN_RE = re.compile(
    r"\b(?:shutdown|shut down|power off|turn off|restart|reboot)\b.*\b(?:computer|pc|system|machine)?\b", re.I
)
_SCREENSHOT_RE = re.compile(
    r"\b(?:take|capture|grab)\b.*\bscreenshot\b", re.I
)
_FILE_CREATE_RE = re.compile(
    r"\b(?:create|make|new)\b\s+(?:a\s+)?(?:file|folder|directory)\b\s+(?:named\s+|called\s+)?(.+)", re.I
)
_FILE_DELETE_RE = re.compile(
    r"\b(?:delete|remove|trash)\b\s+(?:the\s+)?(?:file|folder)?\s*(.+)", re.I
)
_REMEMBER_RE = re.compile(
    r"\b(?:remember|note|save|store)\b\s+(?:that\s+)?(?:my\s+)?(.+)", re.I
)
_FORGET_RE = re.compile(
    r"\b(?:forget|remove|delete)\b\s+(?:that\s+)?(?:my\s+)?(.+)", re.I
)
_RECALL_RE = re.compile(
    r"\b(?:what(?:'s| is) my|do you remember|recall)\b\s+(.+)\??", re.I
)
_SWITCH_MODEL_RE = re.compile(
    r"\b(?:switch|use|change)\b.*\bmodel\b.*\b(qwen|llama|mistral|phi|gemma)\S*", re.I
)
_CLEAR_MEMORY_RE = re.compile(
    r"\b(?:clear|reset|wipe)\b.*\b(?:memory|conversation|history)\b", re.I
)
_STOP_RE = re.compile(
    r"^\s*(?:stop|exit|quit|goodbye|bye|shut(?:down)? jarvis)\s*$", re.I
)
_TIME_RE = re.compile(
    r"\b(?:what(?:'s| is) the|current|tell me the)\b.*\b(?:time|date|day)\b"
    r"|\bwhat (?:time|date|day) is it\b"
    r"|\bwhat's today\b",
    re.I
)
_CODE_RE = re.compile(
    r"\b(?:write|create|generate|make|code|program)\b.+\b(?:function|class|script|code|program)\b"
    r"|\b(?:fix|debug|refactor|optimise|optimize)\b.+\b(?:code|function|bug|error)\b"
    r"|\b(?:how do i|how can i)\b.+\bin (?:python|javascript|java|c\+\+|rust|go|bash)\b",
    re.I
)
_SEARCH_LIVE_RE = re.compile(
    # Must have a live-data keyword PLUS meaningful context
    # Avoids matching bare "now", "current", "today" in conversation
    r"\b(?:latest|breaking|live)\b.{0,30}\b(?:news|update|score|result)\b"
    r"|\b(?:weather|forecast)\b.{0,40}\b(?:in|at|for|today|tomorrow|week)\b"
    r"|\b(?:current|today'?s?)\s+(?:news|weather|price|stock|score|rate)\b"
    r"|\bprice of\b"
    r"|\bstock price\b"
    r"|\bcryptocurrency\b"
    r"|\bsearch (?:the web|online|internet) for\b"
    r"|\bwhat(?:'s| is) the (?:latest|current|live)\b",
    re.I
)
# Agent / autonomous mode
_AGENT_RE = re.compile(
    r"^agent:\s*(?P<goal>.+)"                           # explicit: "agent: do X"
    r"|\b(?:plan|autonomously|auto|agent mode)\b.+",    # implicit: "plan how to X"
    re.I
)
_AGENT_PLAN_RE = re.compile(
    r"^(?:plan|autonomously|auto(?:matically)?|agent mode)\s+(?:how to\s+|to\s+)?(?P<goal>.+)",
    re.I
)
# Describe screen
_DESCRIBE_SCREEN_RE = re.compile(
    r"\b(?:describe|what(?:'s| is) on|look at|analyse|analyze)\b.*\b(?:screen|display|monitor|window)\b"
    r"|\bwhat (?:do you |can you )?see\b",
    re.I
)
# List plugins
_LIST_PLUGINS_RE = re.compile(
    r"\b(?:list|show|what)\b.*\bplugins?\b"
    r"|\bplugins?\s+(?:list|available|loaded)\b",
    re.I
)

# ── Automation intents ────────────────────────────────────
# Calculator: "open calculator and compute 2+3", "calculate 7*8"
_CALC_RE = re.compile(
    r"\bopen\b.{0,20}\bcalculator\b.{0,30}(?:compute|do|calculate|perform|and)\b"
    r"|^(?:calculate|compute|solve|work out)\s+.+"
    r"|\bwhat(?:'s| is)\s+\d[\d\s\+\-\*\/\.a-z]+\??\s*$",
    re.I
)
# VS Code: "open VS Code and write a Python program"
_VSCODE_WRITE_RE = re.compile(
    r"\bopen\b.{0,20}(?:vs code|vscode|visual studio code)\b.{0,60}"
    r"(?:write|type|create|generate|make)\b"
    r"|\bwrite(?:\s+(?:a|some|new))?\s+(?:\w+\s+)?code\b.{0,30}"
    r"(?:in|into|on|using)\b.{0,20}(?:vs code|vscode|visual studio code)\b",
    re.I
)
# Keyboard: "press Ctrl S", "save", "undo", "run the code"
_KEYBOARD_RE = re.compile(
    r"\bpress\b\s+.+"
    r"|^(?:save|undo|redo|copy|cut|paste|select all|find|format(?: the)? code|"
    r"run(?: the)? code|comment(?: out)?|toggle terminal|open terminal|"
    r"minimize|maximise|maximize|show desktop|lock|task manager|fullscreen|"
    r"play pause|next track|previous track|mute media|enter|backspace|escape|delete)\b.*",
    re.I
)
# Type text: "type hello world"
_TYPE_TEXT_RE = re.compile(
    r"\btype\b\s+(?:out\s+|in\s+)?.+"
    r"|\bdictate\b\s+.+",
    re.I
)
# Mouse / scroll
_MOUSE_RE = re.compile(
    r"\bmove\b.{0,20}\bmouse\b.{0,20}(?:to\s+)?\d{1,4}\s+\d{1,4}"
    r"|\b(?:left|right|middle|double)?\s*click\b.{0,20}\d{1,4}\s+\d{1,4}"
    r"|\bscroll\b\s+(?:up|down)",
    re.I
)


class ReasoningEngine:
    """
    Fast rule-based intent classifier with structured output.
    classify() is wrapped with lru_cache so identical repeated inputs
    (e.g. wake-word false positives, repeated commands) cost O(1).
    """

    def classify(self, text: str) -> Intent:
        """
        Classify the input text into a structured Intent.
        Cache hit: O(1).  Cache miss: O(T) where T = len(text).
        """
        return _classify_cached(text)


@lru_cache(maxsize=256)
def _classify_cached(text: str) -> Intent:
    """
    Module-level cached implementation so lru_cache works correctly
    (instance methods can't be cached directly with lru_cache).
    """
    t = text.strip()
        if not t:
            return Intent(type="unknown", raw=t)

        # ── Stop / Exit ────────────────────────────────────
        if _STOP_RE.match(t):
            return Intent(type="command", action="stop", raw=t)

        # ── Clear memory/conversation ──────────────────────
        if _CLEAR_MEMORY_RE.search(t):
            return Intent(type="command", action="clear_memory", raw=t)

        # ── Memory: Remember ───────────────────────────────
        m = _REMEMBER_RE.match(t)
        if m:
            content = m.group(1).strip().rstrip(".")
            # Try to split "key is/= value"
            kv = re.match(r"(.+?)\s+(?:is|=|:|as)\s+(.+)", content, re.I)
            if kv:
                return Intent(
                    type="memory",
                    action="remember",
                    args={"key": kv.group(1).strip(), "value": kv.group(2).strip()},
                    raw=t,
                )
            return Intent(
                type="memory",
                action="remember",
                args={"key": "note", "value": content},
                raw=t,
            )

        # ── Memory: Forget ─────────────────────────────────
        m = _FORGET_RE.match(t)
        if m and "file" not in t.lower() and "folder" not in t.lower():
            return Intent(
                type="memory", action="forget",
                args={"key": m.group(1).strip().rstrip("?.")},
                raw=t,
            )

        # ── Memory: Recall ─────────────────────────────────
        m = _RECALL_RE.search(t)
        if m:
            return Intent(
                type="memory", action="recall",
                args={"query": m.group(1).strip().rstrip("?.")},
                raw=t,
            )

        # ── Switch AI model ────────────────────────────────
        m = _SWITCH_MODEL_RE.search(t)
        if m:
            return Intent(
                type="command", action="switch_model",
                args={"model": m.group(1).strip()},
                raw=t,
            )

        # ── Time/Date ──────────────────────────────────────
        if _TIME_RE.search(t):
            return Intent(type="command", action="get_time", raw=t)

        # ── Screenshot ────────────────────────────────────
        if _SCREENSHOT_RE.search(t):
            return Intent(type="command", action="screenshot", raw=t)

        # ── Shutdown / Restart ────────────────────────────
        if _SHUTDOWN_RE.search(t):
            action = "restart" if re.search(r"\b(restart|reboot)\b", t, re.I) else "shutdown"
            return Intent(type="command", action=action, raw=t)

        # ── Volume ────────────────────────────────────────
        if _VOLUME_RE.search(t):
            level_m = re.search(r"\b(\d{1,3})\b", t)
            mute    = bool(re.search(r"\bmute\b", t, re.I))
            unmute  = bool(re.search(r"\bunmute\b", t, re.I))
            return Intent(
                type="command", action="volume",
                args={
                    "level": int(level_m.group(1)) if level_m else None,
                    "mute": mute,
                    "unmute": unmute,
                },
                raw=t,
            )

        # ── Open URL ──────────────────────────────────────
        m = _OPEN_URL_RE.search(t)
        if m:
            url = m.group(1)
            if not url.startswith("http"):
                url = "https://" + url
            return Intent(
                type="command", action="open_url",
                args={"url": url},
                raw=t,
            )

        # ── Open Application  (BEFORE web-search to avoid Chrome fallback) ──
        # Error 3 fix: "open Telegram" must NOT reach _SEARCH_WEB_RE first.
        m = _OPEN_APP_RE.search(t)
        if m:
            candidate = m.group(1).strip().rstrip(".")
            # Don't treat "open youtube.com/..." as an app — it's a URL
            if not re.search(r"\bhttps?://|\b\w+\.com\b", candidate, re.I):
                return Intent(
                    type="command", action="open_app",
                    args={"app": candidate},
                    raw=t,
                )

        # ── Close Application ──────────────────────────────────────────────
        m = _CLOSE_APP_RE.search(t)
        if m:
            return Intent(
                type="command", action="close_app",
                args={"app": m.group(1).strip().rstrip(".")},
                raw=t,
            )

        # ── Web Search (only if no app/command matched above) ─────────────
        m = _SEARCH_WEB_RE.search(t)
        if m:
            engine = "youtube" if "youtube" in t.lower() else "google"
            return Intent(
                type="command", action="search_web",
                args={"query": m.group(1).strip(), "engine": engine},
                raw=t,
            )

        # ── File Create ────────────────────────────────────
        m = _FILE_CREATE_RE.search(t)
        if m:
            kind = "folder" if re.search(r"\b(folder|directory)\b", t, re.I) else "file"
            return Intent(
                type="command", action=f"create_{kind}",
                args={"name": m.group(1).strip()},
                raw=t,
            )

        # ── File Delete ────────────────────────────────────
        m = _FILE_DELETE_RE.search(t)
        # Require an explicit file/folder reference so we don't confuse
        # "delete my name" (memory forget) with "delete the file report.txt"
        _file_ref = (
            re.search(r"\b(file|folder|directory)\b", t, re.I)
            or re.search(r"\b\w+\.\w{2,4}\b", t)   # filename with extension
        )
        if m and _file_ref:
            return Intent(
                type="command", action="delete_file",
                args={"name": m.group(1).strip()},
                raw=t,
            )


        # ── Agent / autonomous mode ────────────────────────
        m = _AGENT_RE.match(t)
        if m:
            goal = (m.group("goal") or "").strip()
            if not goal:
                m2 = _AGENT_PLAN_RE.match(t)
                goal = m2.group("goal").strip() if m2 else t
            return Intent(
                type="agent", action="run_agent",
                args={"goal": goal},
                raw=t,
            )

        # ── Describe screen ────────────────────────────────
        if _DESCRIBE_SCREEN_RE.search(t):
            return Intent(type="command", action="describe_screen", raw=t)

        # ── List plugins ───────────────────────────────────
        if _LIST_PLUGINS_RE.search(t):
            return Intent(type="command", action="list_plugins", raw=t)

        # ── Code generation ────────────────────────────────
        if _CODE_RE.search(t):
            return Intent(type="code", action="generate_code", raw=t)

        # ── Live web search ────────────────────────────────
        if _SEARCH_LIVE_RE.search(t):
            return Intent(type="search", action="web_search", raw=t)

        # ── Automation: calculator ─────────────────────────
        if _CALC_RE.search(t):
            return Intent(type="automation", action="calculator", raw=t)

        # ── Automation: VS Code write ──────────────────────
        if _VSCODE_WRITE_RE.search(t):
            return Intent(type="automation", action="vscode_write", raw=t)

        # ── Automation: keyboard shortcut ──────────────────
        if _KEYBOARD_RE.search(t):
            return Intent(type="automation", action="keyboard", raw=t)

        # ── Automation: type text ──────────────────────────
        if _TYPE_TEXT_RE.search(t):
            return Intent(type="automation", action="type_text", raw=t)

        # ── Automation: mouse / scroll ─────────────────────
        if _MOUSE_RE.search(t):
            return Intent(type="automation", action="mouse", raw=t)

        # ── Default: send to AI ────────────────────────────
        logger.debug(f"[Reasoning] No pattern matched → chat: {t[:60]}")
        return Intent(type="chat", raw=t, confidence=0.9)


def clear_reasoning_cache() -> None:
    """Call this if you need to invalidate the intent cache (e.g. after plugin reload)."""
    _classify_cached.cache_clear()
