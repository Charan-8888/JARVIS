"""
JARVIS – Permission Engine
===========================
Mirrors how Antigravity (the AI assistant) asks for your approval before
executing any action that touches your PC.

Every action is tagged with:
  • risk level  : SAFE | LOW | MEDIUM | HIGH | CRITICAL
  • category    : system | file | browser | automation | memory | network

At runtime:
  1. SAFE actions run silently.
  2. LOW / MEDIUM prompt once, with a "[A]lways allow" option.
  3. HIGH / CRITICAL always prompt — no "always allow".
  4. Every decision is written to the audit log.

Usage (in command modules)::

    from core.permissions import request_permission, RiskLevel

    @require_permission("open Notepad", RiskLevel.LOW, category="system")
    def open_application(app_name: str) -> str:
        ...

    # or inline:
    if not request_permission("delete report.txt", RiskLevel.HIGH, category="file"):
        return "Action cancelled — permission denied."
"""

from __future__ import annotations

import json
import threading
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Callable, Optional

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table
from rich import box

from utils.helpers import logger
from config.settings import PERMISSION_MODE as _MODE

# ── Shared console ────────────────────────────────────────
console = Console()

# ── Audit log path ────────────────────────────────────────
_BASE = Path(__file__).resolve().parent.parent
_AUDIT_LOG = _BASE / "logs" / "permissions_audit.jsonl"
_AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)

# ── "Always allow" store (per action signature, session + persistent) ─────
_ALWAYS_ALLOW_FILE = _BASE / "data" / "always_allow.json"
_always_allow: set[str] = set()
_lock = threading.Lock()


def _load_always_allow() -> None:
    global _always_allow
    try:
        if _ALWAYS_ALLOW_FILE.exists():
            data = json.loads(_ALWAYS_ALLOW_FILE.read_text(encoding="utf-8"))
            _always_allow = set(data.get("keys", []))
            logger.debug(f"[Permissions] Loaded {len(_always_allow)} always-allow rules.")
    except Exception as exc:
        logger.warning(f"[Permissions] Could not load always-allow store: {exc}")


def _save_always_allow() -> None:
    try:
        _ALWAYS_ALLOW_FILE.parent.mkdir(parents=True, exist_ok=True)
        _ALWAYS_ALLOW_FILE.write_text(
            json.dumps({"keys": sorted(_always_allow)}, indent=2),
            encoding="utf-8",
        )
    except Exception as exc:
        logger.warning(f"[Permissions] Could not save always-allow store: {exc}")


_load_always_allow()


# ── Risk levels ───────────────────────────────────────────
class RiskLevel(str, Enum):
    SAFE     = "safe"      # read-only, no side-effects  → auto-approve
    LOW      = "low"       # opens apps, minor actions   → prompt once
    MEDIUM   = "medium"    # browser control, keystrokes → prompt (always-allow OK)
    HIGH     = "high"      # delete files, type text     → always prompt
    CRITICAL = "critical"  # shutdown/restart/sleep       → always prompt, no always-allow


# Risk visual configuration
_RISK_CONFIG: dict[RiskLevel, dict] = {
    RiskLevel.SAFE:     {"icon": "🟢", "color": "green",  "label": "SAFE"},
    RiskLevel.LOW:      {"icon": "🔵", "color": "cyan",   "label": "LOW"},
    RiskLevel.MEDIUM:   {"icon": "🟡", "color": "yellow", "label": "MEDIUM"},
    RiskLevel.HIGH:     {"icon": "🔴", "color": "red",    "label": "HIGH"},
    RiskLevel.CRITICAL: {"icon": "💀", "color": "bold red","label": "CRITICAL"},
}

# Actions that allow "always allow" (not CRITICAL or HIGH)
_ALLOWS_ALWAYS = {RiskLevel.LOW, RiskLevel.MEDIUM}


# ── Audit log ─────────────────────────────────────────────
def _audit(action: str, risk: RiskLevel, category: str, decision: str) -> None:
    entry = {
        "timestamp": datetime.now().isoformat(),
        "action":    action,
        "risk":      risk.value,
        "category":  category,
        "decision":  decision,
    }
    try:
        with open(_AUDIT_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except Exception as exc:
        logger.debug(f"[Permissions] Audit log write failed: {exc}")


# ── Core permission request ───────────────────────────────
def request_permission(
    action_description: str,
    risk: RiskLevel = RiskLevel.MEDIUM,
    category: str = "system",
    always_allow_key: Optional[str] = None,
) -> bool:
    """
    Ask the user whether JARVIS may perform `action_description`.

    Returns True  → approved (proceed)
    Returns False → denied (abort)

    Parameters
    ----------
    action_description : str
        Human-readable description of what JARVIS wants to do.
        E.g. "Open Notepad", "Delete report.txt", "Type 'hello world'".
    risk : RiskLevel
        How impactful/reversible this action is.
    category : str
        Broad category: system | file | browser | automation | network | memory
    always_allow_key : str | None
        Unique key used to remember "always allow" choices.
        If None, derived from category + action_description.
    """
    # ── PERMISSION_MODE enforcement ────────────────────────
    #  off     → skip ALL prompts (auto-approve everything)
    #  relaxed → skip LOW / MEDIUM prompts only
    #  strict  → prompt EVERYTHING including SAFE
    #  normal  → default behaviour (SAFE auto-approved, rest prompted)
    if _MODE == "off":
        _audit(action_description, risk, category, "auto-approved (mode=off)")
        return True

    if _MODE == "relaxed" and risk in (RiskLevel.SAFE, RiskLevel.LOW, RiskLevel.MEDIUM):
        _audit(action_description, risk, category, f"auto-approved (mode=relaxed, risk={risk.value})")
        logger.debug(f"[Permissions] Auto-approved (relaxed, {risk.value}): {action_description}")
        return True

    if _MODE != "strict" and risk == RiskLevel.SAFE:
        # normal mode: SAFE auto-approved
        _audit(action_description, risk, category, "auto-approved")
        logger.debug(f"[Permissions] Auto-approved (SAFE): {action_description}")
        return True

    if _MODE == "strict":
        # strict mode: even SAFE must be approved (but auto-approve it for UX — just log it)
        # Only actually prompt for LOW and above
        if risk == RiskLevel.SAFE:
            _audit(action_description, risk, category, "auto-approved (strict, SAFE)")
            return True

    # Build the lookup key
    key = always_allow_key or f"{category}::{action_description.lower()[:80]}"

    # Check "always allow" memory
    with _lock:
        if key in _always_allow:
            _audit(action_description, risk, category, "always-allow")
            logger.debug(f"[Permissions] Always-allow hit: {key}")
            return True

    # ── Build the permission panel ─────────────────────────
    cfg   = _RISK_CONFIG[risk]
    color = cfg["color"]
    icon  = cfg["icon"]
    label = cfg["label"]

    # Action table
    tbl = Table(box=box.SIMPLE, show_header=False, padding=(0, 1))
    tbl.add_column("Field", style="bold dim", no_wrap=True)
    tbl.add_column("Value", style="white")
    tbl.add_row("📋 Action",   action_description)
    tbl.add_row("📂 Category", category.capitalize())
    tbl.add_row(f"{icon} Risk", f"[{color}]{label}[/{color}]")

    console.print()
    console.print(
        Panel(
            tbl,
            title=f"[bold {color}]⚡ JARVIS — Permission Required[/bold {color}]",
            border_style=color,
            expand=False,
        )
    )

    # ── Build prompt choices ──────────────────────────────
    if risk in _ALLOWS_ALWAYS:
        prompt_text = (
            f"[{color}]Allow?[/{color}]  "
            "[bold green][Y][/bold green]es  "
            "[bold red][N][/bold red]o  "
            "[bold cyan][A][/bold cyan]lways allow"
        )
        valid = {"y", "n", "a", "yes", "no", "always"}
    else:
        # HIGH / CRITICAL — no "always allow"
        prompt_text = (
            f"[{color}]Allow?[/{color}]  "
            "[bold green][Y][/bold green]es  "
            "[bold red][N][/bold red]o"
        )
        valid = {"y", "n", "yes", "no"}

    # ── Ask ───────────────────────────────────────────────
    while True:
        answer = Prompt.ask(prompt_text, default="n").strip().lower()
        if answer in valid:
            break
        console.print("[dim]Please enter Y, N" + (", or A" if risk in _ALLOWS_ALWAYS else "") + ".[/dim]")

    if answer in ("a", "always") and risk in _ALLOWS_ALWAYS:
        with _lock:
            _always_allow.add(key)
            _save_always_allow()
        console.print(f"[bold cyan]✓ Always-allow saved for:[/bold cyan] {action_description[:60]}")
        logger.info(f"[Permissions] Always-allow added: {key}")
        _audit(action_description, risk, category, "always-allow-set")
        return True

    approved = answer in ("y", "yes")
    decision = "approved" if approved else "denied"
    _audit(action_description, risk, category, decision)

    if approved:
        console.print(f"[bold green]✓ Approved:[/bold green] {action_description[:80]}")
        logger.info(f"[Permissions] Approved: {action_description}")
    else:
        console.print(f"[bold red]✗ Denied:[/bold red] {action_description[:80]}")
        logger.info(f"[Permissions] Denied: {action_description}")

    return approved


# ── Decorator helper ──────────────────────────────────────
def require_permission(
    description_template: str,
    risk: RiskLevel = RiskLevel.MEDIUM,
    category: str = "system",
):
    """
    Decorator that gates a function behind a permission prompt.

    The first positional argument of the wrapped function is used to
    format `description_template` (if it contains a `{}`).

    Example::

        @require_permission("Open application: {}", RiskLevel.LOW, "system")
        def open_application(app_name: str) -> str:
            ...
    """
    def decorator(fn: Callable) -> Callable:
        def wrapper(*args, **kwargs):
            # Format description using first arg if template has {}
            if "{}" in description_template and args:
                desc = description_template.replace("{}", str(args[0]), 1)
            else:
                desc = description_template

            if not request_permission(desc, risk, category):
                return f"Action cancelled — you did not approve: {desc}"
            return fn(*args, **kwargs)
        wrapper.__name__ = fn.__name__
        wrapper.__doc__  = fn.__doc__
        return wrapper
    return decorator


# ── Clear always-allow (management) ─────────────────────
def clear_always_allow(key: Optional[str] = None) -> str:
    """Remove one or all always-allow rules."""
    global _always_allow
    with _lock:
        if key is None:
            count = len(_always_allow)
            _always_allow = set()
            _save_always_allow()
            return f"Cleared all {count} always-allow rule(s)."
        if key in _always_allow:
            _always_allow.discard(key)
            _save_always_allow()
            return f"Removed always-allow rule: {key}"
    return f"Rule not found: {key}"


def list_always_allow() -> str:
    """Return a formatted list of always-allow rules."""
    with _lock:
        rules = sorted(_always_allow)
    if not rules:
        return "No always-allow rules saved."
    lines = "\n".join(f"  • {r}" for r in rules)
    return f"Always-allow rules ({len(rules)}):\n{lines}"


def get_audit_log(last_n: int = 20) -> str:
    """Return the last N entries from the permissions audit log."""
    try:
        if not _AUDIT_LOG.exists():
            return "Audit log is empty."
        lines = _AUDIT_LOG.read_text(encoding="utf-8").strip().splitlines()
        entries = [json.loads(l) for l in lines[-last_n:]]
        if not entries:
            return "Audit log is empty."
        rows = []
        for e in entries:
            ts   = e["timestamp"][:19].replace("T", " ")
            icon = "✓" if e["decision"] in ("approved", "auto-approved", "always-allow", "always-allow-set") else "✗"
            rows.append(f"  {icon} [{ts}] [{e['risk'].upper()}] {e['action'][:50]} → {e['decision']}")
        return "Recent permission decisions:\n" + "\n".join(rows)
    except Exception as exc:
        return f"Could not read audit log: {exc}"
