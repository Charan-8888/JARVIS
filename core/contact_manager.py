"""
JARVIS – Contact Manager
=========================
Stores contacts with their preferred communication apps.
JARVIS learns contact preferences over time.

Commands:
    "Charan's WhatsApp number is 9876543210"
    "Add John's Telegram as @johnsmith"
    "Who is Charan?"
    "How do I contact Priya?"

Storage: data/contacts.json  (plain JSON, fully editable)
"""

from __future__ import annotations

import json
import re
import threading
from difflib import SequenceMatcher
from pathlib import Path
from typing import Optional

from utils.helpers import logger

# ── Storage ───────────────────────────────────────────────
_BASE      = Path(__file__).resolve().parent.parent
_STORE     = _BASE / "data" / "contacts.json"
_lock      = threading.Lock()

# App priority order (most preferred first)
APP_PRIORITY = ["whatsapp", "telegram", "signal", "phone", "email", "instagram", "discord", "slack"]

# ── Contact schema ────────────────────────────────────────
# {
#   "charan": {
#     "display_name": "Charan",
#     "aliases": ["bro", "charan bhai"],
#     "apps": {
#       "whatsapp": "+91-9876543210",
#       "telegram": "@charan8888",
#       "email":    "charan@example.com"
#     },
#     "preferred_app": "whatsapp",
#     "notes": "Best friend"
#   }
# }

_contacts: dict[str, dict] = {}


def _load() -> None:
    global _contacts
    try:
        if _STORE.exists():
            _contacts = json.loads(_STORE.read_text(encoding="utf-8"))
            logger.debug(f"[Contacts] Loaded {len(_contacts)} contact(s).")
        else:
            _contacts = {}
    except Exception as exc:
        logger.warning(f"[Contacts] Load error: {exc}")
        _contacts = {}


def _save() -> None:
    try:
        _STORE.parent.mkdir(parents=True, exist_ok=True)
        _STORE.write_text(json.dumps(_contacts, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception as exc:
        logger.warning(f"[Contacts] Save error: {exc}")


_load()


# ── Fuzzy name matching ───────────────────────────────────
def _normalise(name: str) -> str:
    return name.lower().strip()


def _similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b).ratio()


def find_contact(name: str, threshold: float = 0.6) -> Optional[dict]:
    """
    Fuzzy-search contacts by name or alias.
    Returns the best-matching contact dict, or None.
    """
    query = _normalise(name)
    best_score, best_key = 0.0, None

    with _lock:
        for key, contact in _contacts.items():
            # Exact match on key
            if query == key:
                return {**contact, "_key": key}
            # Check display name
            score = _similarity(query, _normalise(contact.get("display_name", key)))
            if score > best_score:
                best_score, best_key = score, key
            # Check aliases
            for alias in contact.get("aliases", []):
                s = _similarity(query, _normalise(alias))
                if s > best_score:
                    best_score, best_key = s, key
            # Check if query is a substring
            if query in key or key in query:
                if 0.8 > best_score:
                    best_score, best_key = 0.8, key

    if best_key and best_score >= threshold:
        result = {**_contacts[best_key], "_key": best_key}
        logger.debug(f"[Contacts] Matched '{name}' → '{best_key}' (score={best_score:.2f})")
        return result
    return None


def get_best_app(contact: dict) -> Optional[str]:
    """Return the best available messaging app for this contact."""
    preferred = contact.get("preferred_app")
    apps = contact.get("apps", {})
    if preferred and preferred in apps:
        return preferred
    # Fall through priority list
    for app in APP_PRIORITY:
        if app in apps:
            return app
    return None


def add_contact(
    name: str,
    app: str,
    identifier: str,
    preferred: bool = False,
    alias: Optional[str] = None,
    notes: str = "",
) -> str:
    """
    Add or update a contact.
    identifier = phone number, @username, or email address.
    """
    key = _normalise(name)
    app = app.lower().strip()

    with _lock:
        existing = _contacts.get(key, {
            "display_name": name.strip(),
            "aliases": [],
            "apps": {},
            "preferred_app": None,
            "notes": notes,
        })
        existing["apps"][app] = identifier
        if preferred or existing.get("preferred_app") is None:
            existing["preferred_app"] = app
        if alias and alias not in existing["aliases"]:
            existing["aliases"].append(_normalise(alias))
        existing["notes"] = notes or existing.get("notes", "")
        _contacts[key] = existing
        _save()

    logger.info(f"[Contacts] Saved {name} → {app}: {identifier}")
    return f"Got it! I've saved {name}'s {app} as {identifier}."


def set_preferred_app(name: str, app: str) -> str:
    """Set the preferred communication app for a contact."""
    contact = find_contact(name)
    if not contact:
        return f"I don't have a contact named '{name}'. Add them first."
    key = contact["_key"]
    app = app.lower().strip()
    with _lock:
        _contacts[key]["preferred_app"] = app
        _save()
    return f"Set {_contacts[key]['display_name']}'s preferred app to {app}."


def describe_contact(name: str) -> str:
    """Return a human-readable description of a contact."""
    c = find_contact(name)
    if not c:
        return f"I don't have anyone named '{name}' in my contacts."
    apps = c.get("apps", {})
    preferred = c.get("preferred_app", "")
    lines = [f"Contact: {c.get('display_name', name)}"]
    for app, ident in apps.items():
        tag = " ← preferred" if app == preferred else ""
        lines.append(f"  {app}: {ident}{tag}")
    if c.get("notes"):
        lines.append(f"  Notes: {c['notes']}")
    return "\n".join(lines)


def list_contacts() -> str:
    """List all saved contacts."""
    with _lock:
        if not _contacts:
            return "No contacts saved yet. Say 'Add John's WhatsApp as +91-9876543210'."
        rows = []
        for key, c in sorted(_contacts.items()):
            apps = ", ".join(c.get("apps", {}).keys())
            rows.append(f"  • {c.get('display_name', key)} — {apps}")
        return f"Contacts ({len(_contacts)}):\n" + "\n".join(rows)


def delete_contact(name: str) -> str:
    """Remove a contact entirely."""
    c = find_contact(name)
    if not c:
        return f"No contact found for '{name}'."
    key = c["_key"]
    with _lock:
        del _contacts[key]
        _save()
    return f"Deleted contact: {c.get('display_name', name)}."


# ── Parsing helpers for natural language ─────────────────
_ADD_CONTACT_RE = re.compile(
    r"(?:add|save|store|remember)\s+(.+?)(?:'s|s)?\s+"
    r"(whatsapp|telegram|signal|phone|email|instagram|discord|slack|number|contact)"
    r"\s+(?:is|as|:|=)?\s*(.+)",
    re.I
)
_PREF_RE = re.compile(
    r"(.+?)(?:'s)?\s+preferred\s+app\s+(?:is|should be|=)\s*(.+)", re.I
)


def parse_contact_command(text: str) -> Optional[str]:
    """Try to parse and execute a contact management command. Returns response or None."""
    m = _ADD_CONTACT_RE.search(text)
    if m:
        name, app, ident = m.group(1).strip(), m.group(2).strip(), m.group(3).strip()
        # normalise app name
        if "number" in app.lower() or "phone" in app.lower():
            app = "phone"
        return add_contact(name, app, ident)

    m = _PREF_RE.search(text)
    if m:
        return set_preferred_app(m.group(1).strip(), m.group(2).strip())

    if re.search(r"\b(list|show|all)\b.{0,10}\bcontacts?\b", text, re.I):
        return list_contacts()

    m = re.search(r"(?:who is|tell me about|info on|contact for)\s+(.+)", text, re.I)
    if m:
        return describe_contact(m.group(1).strip().rstrip("?."))

    return None
