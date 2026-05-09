"""
JARVIS – Goal Intelligence Engine (GIE)
========================================
This is what makes JARVIS like Antigravity.

Instead of requiring "Open WhatsApp → search Charan → type message → send",
the user simply says: "Message Charan that I'll be late."

JARVIS:
  1. Classifies the HIGH-LEVEL GOAL  (send_message, play_music, navigate, etc.)
  2. Extracts entities               (who, what, where, when, how)
  3. Picks the best app/workflow
  4. Asks permission (via permissions engine)
  5. Executes the full workflow end-to-end

Supported goal families:
  ┌─────────────────┬────────────────────────────────────────────────┐
  │ GOAL            │ EXAMPLE PHRASES                                │
  ├─────────────────┼────────────────────────────────────────────────┤
  │ send_message    │ "message John hi", "text mom I'm home"         │
  │ make_call       │ "call John", "video call Sarah"                │
  │ send_email      │ "email boss the report is done"                │
  │ play_music      │ "play Blinding Lights", "play some chill music"│
  │ play_video      │ "play Interstellar on YouTube"                 │
  │ navigate        │ "take me to airport", "directions to MGRoad"   │
  │ search_info     │ "who is Elon Musk", "what is quantum computing"│
  │ set_reminder    │ "remind me at 5pm to call John"                │
  │ open_app        │ "open Photoshop", "launch VS Code"             │
  │ open_file       │ "open my resume", "find budget.xlsx"           │
  │ web_search      │ "search best Python tutorials"                 │
  │ order_food      │ "order food from Zomato", "I'm hungry"         │
  │ manage_contact  │ "add John's WhatsApp", "who is Sarah"          │
  └─────────────────┴────────────────────────────────────────────────┘
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Optional, Any

from utils.helpers import logger
from core.permissions import request_permission, RiskLevel
from core.contact_manager import (
    find_contact, get_best_app, parse_contact_command, describe_contact
)


# ═══════════════════════════════════════════════════════════
#  GOAL DATA STRUCTURE
# ═══════════════════════════════════════════════════════════

@dataclass
class Goal:
    """A high-level user goal with extracted entities."""
    intent:  str          # e.g. "send_message"
    who:     str = ""     # person / contact name
    what:    str = ""     # content / query / song / destination
    app:     str = ""     # preferred or detected app
    when:    str = ""     # time string for reminders
    where:   str = ""     # location
    raw:     str = ""     # original user text
    extras:  dict = field(default_factory=dict)
    confidence: float = 1.0


# ═══════════════════════════════════════════════════════════
#  PATTERN TABLES  (fast regex, ordered by specificity)
# ═══════════════════════════════════════════════════════════

# ── Messaging ────────────────────────────────────────────
_MSG_RE = re.compile(
    r"(?:message|msg|text|send(?: a)?(?: message)?|whatsapp|telegram|ping|dm|chat with|write to|tell)\s+"
    r"(?P<who>\w[\w\s]{0,30}?)"
    r"(?:\s+(?:that|saying|to say|:))?\s+"
    r"(?P<what>.+)",
    re.I
)
_MSG_TO_RE = re.compile(
    r"(?:send|write|compose)\s+(?:a\s+)?(?:message|msg|text|note)\s+to\s+"
    r"(?P<who>\w[\w\s]{0,30}?)"
    r"(?:\s+(?:saying|that|:))?\s*"
    r"(?P<what>.+)?",
    re.I
)
_QUICK_MSG_RE = re.compile(
    r"^(?P<who>\w+)\s+(?P<what>.{3,})$", re.I  # "John hey buddy" last resort
)

# ── Calling ───────────────────────────────────────────────
_CALL_RE = re.compile(
    r"(?:call|ring|phone|facetime|video call|voice call)\s+(?P<who>.+?)(?:\s+on\s+(?P<app>\w+))?$",
    re.I
)

# ── Email ────────────────────────────────────────────────
_EMAIL_RE = re.compile(
    r"(?:email|mail|send an email|write an email)\s+(?:to\s+)?(?P<who>.+?)"
    r"(?:\s+(?:about|saying|that|re:|subject:)\s+(?P<subject>.+?))?"
    r"(?:\s+(?:body:|message:|saying:)\s+(?P<body>.+))?$",
    re.I
)

# ── Music ────────────────────────────────────────────────
_MUSIC_RE = re.compile(
    r"(?:play|listen to|put on|queue)\s+"
    r"(?:some\s+)?(?P<what>.+?)"
    r"(?:\s+on\s+(?P<app>spotify|youtube|music|soundcloud))?$",
    re.I
)
_MUSIC_STOP_RE = re.compile(r"\b(?:stop|pause|mute)\b.*\b(?:music|song|spotify|playing)\b", re.I)
_MUSIC_SKIP_RE = re.compile(r"\b(?:next|skip)\b.*\b(?:song|track|music)\b", re.I)

# ── Navigation ────────────────────────────────────────────
_NAV_RE = re.compile(
    r"(?:navigate|directions?|take me|go|drive)\s+to\s+(?P<where>.+?)(?:\s+from\s+(?P<origin>.+))?$",
    re.I
)
_NAV2_RE = re.compile(
    r"how (?:do i|to) (?:get|go) to\s+(?P<where>.+)", re.I
)
_MAPS_RE = re.compile(
    r"(?:open|show|find on)\s+(?:google\s+)?maps?\s+(?:for\s+)?(?P<where>.+)", re.I
)

# ── Web Search / Info ─────────────────────────────────────
_INFO_RE = re.compile(
    r"(?:who|what|when|where|why|how)\s+(?:is|are|was|were|does|do|did|can|should|would)\s+(?P<what>.+)\??",
    re.I
)
_WIKI_RE = re.compile(r"(?:tell me about|wikipedia|explain|define)\s+(?P<what>.+)", re.I)
_SEARCH_RE = re.compile(
    r"(?:search|google|look up|find info|find out)\s+(?:for\s+|about\s+)?(?P<what>.+)", re.I
)

# ── Reminder / Alarm ─────────────────────────────────────
_REMIND_RE = re.compile(
    r"(?:remind|reminder|alarm|set alarm|set reminder)\s+(?:me\s+)?(?:to\s+)?(?P<what>.+?)"
    r"(?:\s+at\s+|\s+in\s+|\s+on\s+)(?P<when>.+)",
    re.I
)
_REMIND2_RE = re.compile(
    r"(?:remind me|set a reminder)\s+at\s+(?P<when>.+?)\s+to\s+(?P<what>.+)", re.I
)

# ── Food ordering ─────────────────────────────────────────
_FOOD_RE = re.compile(
    r"(?:order|book|get)\s+(?:some\s+)?(?:food|pizza|burger|sushi|lunch|dinner|breakfast|snack)"
    r"(?:\s+from\s+(?P<app>zomato|swiggy|uber eats|doordash))?",
    re.I
)
_HUNGRY_RE = re.compile(r"\b(?:i(?:'m| am) hungry|order food|get food)\b", re.I)

# ── Open file ─────────────────────────────────────────────
_FILE_RE = re.compile(
    r"(?:open|find|show me|locate)\s+(?:my\s+)?(?P<file>.+?)"
    r"(?:\s+file|\s+document|\s+folder)?$",
    re.I
)

# ── Social media posting ──────────────────────────────────
_POST_RE = re.compile(
    r"(?:post|tweet|share|upload)\s+(?:on|to|a)?\s*(?P<app>twitter|instagram|facebook|linkedin)?\s*"
    r"(?P<what>.+)?",
    re.I
)


# ═══════════════════════════════════════════════════════════
#  GOAL EXTRACTOR
# ═══════════════════════════════════════════════════════════

def extract_goal(text: str) -> Optional[Goal]:
    """
    Parse natural language text into a structured Goal.
    Returns None if no high-level goal is detected.
    """
    t = text.strip()

    # ── Contact management ─────────────────────────────────
    if re.search(r"\b(?:add|save|store|remember)\b.{0,20}\b(?:contact|number|whatsapp|telegram|email|phone)\b", t, re.I):
        return Goal(intent="manage_contact", what=t, raw=t)
    if re.search(r"\b(?:who is|tell me about|contact for|info on)\b.+", t, re.I):
        return Goal(intent="describe_contact", what=t, raw=t)

    # ── Messaging ─────────────────────────────────────────
    m = _MSG_RE.match(t)
    if m:
        who  = m.group("who").strip().rstrip(",.;:")
        what = m.group("what").strip()
        return Goal(intent="send_message", who=who, what=what, raw=t)

    m = _MSG_TO_RE.match(t)
    if m:
        who  = m.group("who").strip().rstrip(",.;:")
        what = (m.group("what") or "").strip()
        return Goal(intent="send_message", who=who, what=what, raw=t)

    # ── Calling ───────────────────────────────────────────
    m = _CALL_RE.match(t)
    if m:
        who  = m.group("who").strip()
        app  = (m.group("app") or "").strip().lower()
        is_video = bool(re.search(r"\bvideo\b", t, re.I))
        return Goal(intent="make_call", who=who, app=app, raw=t,
                    extras={"video": is_video})

    # ── Email ─────────────────────────────────────────────
    m = _EMAIL_RE.match(t)
    if m:
        who     = m.group("who").strip() if m.group("who") else ""
        subject = (m.group("subject") or "").strip()
        body    = (m.group("body") or "").strip()
        return Goal(intent="send_email", who=who, what=body,
                    raw=t, extras={"subject": subject})

    # ── Music: stop / skip ───────────────────────────────
    if _MUSIC_STOP_RE.search(t):
        return Goal(intent="music_control", what="pause", raw=t)
    if _MUSIC_SKIP_RE.search(t):
        return Goal(intent="music_control", what="next", raw=t)

    # ── Music: play ──────────────────────────────────────
    m = _MUSIC_RE.match(t)
    if m:
        what = m.group("what").strip()
        app  = (m.group("app") or "").strip().lower()
        # Don't match "play a movie" or "play a game" here
        if not re.search(r"\b(game|movie|film|video|youtube)\b", what, re.I):
            return Goal(intent="play_music", what=what, app=app, raw=t)

    # ── Video / YouTube ───────────────────────────────────
    if re.search(r"\b(watch|youtube|play.*video|stream)\b", t, re.I):
        m = re.search(r"(?:watch|play|stream|put on)\s+(?P<what>.+?)(?:\s+on youtube)?$", t, re.I)
        what = m.group("what").strip() if m else t
        return Goal(intent="play_video", what=what, app="youtube", raw=t)

    # ── Navigation ────────────────────────────────────────
    m = _NAV_RE.search(t) or _NAV2_RE.search(t) or _MAPS_RE.search(t)
    if m:
        where  = m.group("where").strip()
        origin = m.groupdict().get("origin") or ""
        return Goal(intent="navigate", where=where, raw=t, extras={"origin": origin})

    # ── Food ordering ─────────────────────────────────────
    if _FOOD_RE.search(t) or _HUNGRY_RE.search(t):
        m = _FOOD_RE.search(t)
        app = m.group("app") if m and m.group("app") else "zomato"
        return Goal(intent="order_food", app=app, raw=t)

    # ── Reminder ─────────────────────────────────────────
    m = _REMIND_RE.search(t) or _REMIND2_RE.search(t)
    if m:
        what = (m.groupdict().get("what") or "").strip()
        when = (m.groupdict().get("when") or "").strip()
        return Goal(intent="set_reminder", what=what, when=when, raw=t)

    # ── Search / Info ─────────────────────────────────────
    if _WIKI_RE.match(t):
        m = _WIKI_RE.match(t)
        return Goal(intent="search_info", what=m.group("what").strip(), app="wikipedia", raw=t)

    if _SEARCH_RE.match(t):
        m = _SEARCH_RE.match(t)
        return Goal(intent="web_search", what=m.group("what").strip(), raw=t)

    return None  # no goal recognized → fall through to AI chat


# ═══════════════════════════════════════════════════════════
#  GOAL EXECUTOR
# ═══════════════════════════════════════════════════════════

def execute_goal(goal: Goal, ai=None) -> str:
    """
    Execute a recognised high-level goal end-to-end.
    Asks for permission via the permissions engine before acting.
    """
    from core.workflow_engine import (
        MESSAGING_WORKFLOWS, CALL_WORKFLOWS, MUSIC_WORKFLOWS,
        whatsapp_send_message, telegram_send_message,
        gmail_compose, outlook_compose,
        spotify_play, youtube_play,
        navigate_to, set_reminder, google_search, wikipedia_search,
        whatsapp_call, discord_message, instagram_dm,
        open_folder,
    )

    intent = goal.intent

    # ── Contact management ─────────────────────────────────
    if intent == "manage_contact":
        result = parse_contact_command(goal.what)
        return result or "I didn't understand that contact command."

    if intent == "describe_contact":
        m = re.search(r"(?:who is|tell me about|contact for|info on)\s+(.+)", goal.what, re.I)
        name = m.group(1).strip() if m else goal.what
        return describe_contact(name)

    # ── Messaging ─────────────────────────────────────────
    if intent == "send_message":
        if not goal.who:
            return "Who should I message? Please say a name."
        if not goal.what:
            return f"What should I tell {goal.who}?"

        # Look up contact
        contact = find_contact(goal.who)
        if not contact:
            return (f"I don't have {goal.who}'s contact saved. "
                    f"Say 'Add {goal.who}'s WhatsApp as [number]' first.")

        # Pick best app
        app = goal.app or get_best_app(contact)
        if not app:
            return f"I don't know how to reach {goal.who}. What app should I use?"

        # Get identifier
        identifier = contact.get("apps", {}).get(app, goal.who)

        # Permission
        if not request_permission(
            f"Send message to {goal.who} on {app.title()}: \"{goal.what[:60]}\"",
            RiskLevel.MEDIUM,
            category="automation",
            always_allow_key=f"msg::{app}::{goal.who.lower()}",
        ):
            return "Message cancelled."

        # Execute workflow
        workflow = MESSAGING_WORKFLOWS.get(app)
        if workflow:
            return workflow(identifier if "@" in identifier or "+" in identifier else goal.who, goal.what)
        return f"I don't have a {app} messaging workflow yet. Supported: WhatsApp, Telegram, Discord."

    # ── Calling ───────────────────────────────────────────
    if intent == "make_call":
        if not goal.who:
            return "Who should I call?"

        contact = find_contact(goal.who)
        app = goal.app or (get_best_app(contact) if contact else "whatsapp")
        is_video = goal.extras.get("video", False)
        call_type = "video call" if is_video else "voice call"

        if not request_permission(
            f"Make {call_type} to {goal.who} on {app.title()}",
            RiskLevel.MEDIUM,
            category="automation",
        ):
            return "Call cancelled."

        workflow = CALL_WORKFLOWS.get(app)
        if workflow:
            return workflow(goal.who, video=is_video)
        # Fallback: open WhatsApp with the person
        return whatsapp_call(goal.who, video=is_video)

    # ── Email ─────────────────────────────────────────────
    if intent == "send_email":
        if not goal.who:
            return "Who should I email?"

        # Try to find email in contacts
        contact = find_contact(goal.who)
        to_addr = ""
        if contact:
            to_addr = contact.get("apps", {}).get("email", "")
        if not to_addr:
            to_addr = goal.who  # maybe they said the address directly

        subject = goal.extras.get("subject", "Message from JARVIS")
        body    = goal.what

        if not request_permission(
            f"Compose email to {goal.who}: subject='{subject[:40]}'",
            RiskLevel.MEDIUM,
            category="automation",
        ):
            return "Email cancelled."

        # Try Outlook first, then Gmail
        if _find_outlook():
            return outlook_compose(to_addr, subject, body)
        return gmail_compose(to_addr, subject, body)

    # ── Music ─────────────────────────────────────────────
    if intent == "play_music":
        if not goal.what:
            return "What should I play?"

        app = goal.app or "spotify"
        if not request_permission(
            f"Play '{goal.what}' on {app.title()}",
            RiskLevel.LOW,
            category="automation",
            always_allow_key=f"music::{app}",
        ):
            return "Music cancelled."

        workflow = MUSIC_WORKFLOWS.get(app)
        if workflow:
            return workflow(goal.what)
        return spotify_play(goal.what)

    if intent == "music_control":
        import pyautogui as _pag
        if goal.what == "pause":
            _pag.press("playpause")
            return "Music paused."
        if goal.what == "next":
            _pag.press("nexttrack")
            return "Skipped to next track."

    # ── Video ─────────────────────────────────────────────
    if intent == "play_video":
        if not request_permission(
            f"Open YouTube: '{goal.what[:60]}'",
            RiskLevel.LOW,
            category="browser",
            always_allow_key="video::youtube",
        ):
            return "Cancelled."
        return youtube_play(goal.what)

    # ── Navigation ────────────────────────────────────────
    if intent == "navigate":
        origin = goal.extras.get("origin", "")
        if not request_permission(
            f"Open Google Maps: directions to '{goal.where}'",
            RiskLevel.LOW,
            category="browser",
            always_allow_key="nav::maps",
        ):
            return "Navigation cancelled."
        return navigate_to(goal.where, origin)

    # ── Reminder ─────────────────────────────────────────
    if intent == "set_reminder":
        if not request_permission(
            f"Set reminder: '{goal.what}' at {goal.when}",
            RiskLevel.LOW,
            category="system",
        ):
            return "Reminder cancelled."
        return set_reminder(goal.what, goal.when)

    # ── Web search ────────────────────────────────────────
    if intent == "web_search":
        if not request_permission(
            f"Search Google: '{goal.what[:60]}'",
            RiskLevel.LOW,
            category="browser",
            always_allow_key="browser::google_search",
        ):
            return "Search cancelled."
        return google_search(goal.what)

    if intent == "search_info":
        app = goal.app
        if not request_permission(
            f"Search {'Wikipedia' if app == 'wikipedia' else 'Google'}: '{goal.what[:60]}'",
            RiskLevel.LOW,
            category="browser",
            always_allow_key=f"browser::{app}_search",
        ):
            return "Search cancelled."
        if app == "wikipedia":
            return wikipedia_search(goal.what)
        return google_search(goal.what)

    # ── Food ordering ─────────────────────────────────────
    if intent == "order_food":
        app = goal.app or "zomato"
        if not request_permission(
            f"Open {app.title()} to order food",
            RiskLevel.LOW,
            category="browser",
        ):
            return "Cancelled."
        import webbrowser
        urls = {
            "zomato":   "https://www.zomato.com",
            "swiggy":   "https://www.swiggy.com",
            "uber eats":"https://www.ubereats.com",
        }
        webbrowser.open(urls.get(app.lower(), "https://www.zomato.com"))
        return f"Opened {app.title()} for food ordering."

    return None  # let caller fall through to AI


def _find_outlook() -> bool:
    """Check if Outlook is running or installed."""
    try:
        import psutil
        for proc in psutil.process_iter(["name"]):
            if "outlook" in (proc.info["name"] or "").lower():
                return True
    except Exception:
        pass
    return False


# ═══════════════════════════════════════════════════════════
#  SMART FALLBACK — use AI to parse unrecognised goals
# ═══════════════════════════════════════════════════════════

_GOAL_EXTRACTION_PROMPT = """You are a goal extractor. Given a user request, extract the goal as JSON.

Output ONLY valid JSON with these fields:
{
  "intent": "send_message|make_call|send_email|play_music|play_video|navigate|set_reminder|web_search|order_food|open_app|unknown",
  "who": "person name or empty string",
  "what": "message content, song, search query, or empty string",
  "app": "preferred app or empty string",
  "where": "location or empty string",
  "when": "time or empty string"
}

User request: "{text}"

JSON:"""


def extract_goal_with_ai(text: str, ai) -> Optional[Goal]:
    """Use the AI to extract a goal when regex fails."""
    try:
        import json
        prompt = _GOAL_EXTRACTION_PROMPT.format(text=text)
        response = ai.chat(prompt, force_model="fast")
        # Extract JSON from response
        json_match = re.search(r'\{[^{}]+\}', response, re.DOTALL)
        if not json_match:
            return None
        data = json.loads(json_match.group())
        intent = data.get("intent", "unknown")
        if intent == "unknown":
            return None
        return Goal(
            intent=intent,
            who=data.get("who", ""),
            what=data.get("what", ""),
            app=data.get("app", ""),
            where=data.get("where", ""),
            when=data.get("when", ""),
            raw=text,
            confidence=0.7,
        )
    except Exception as exc:
        logger.debug(f"[GIE] AI goal extraction failed: {exc}")
        return None


# ═══════════════════════════════════════════════════════════
#  MAIN ENTRY POINT
# ═══════════════════════════════════════════════════════════

def process_goal(text: str, ai=None) -> Optional[str]:
    """
    Try to handle text as a high-level goal.
    Returns a response string, or None if no goal was recognized.
    """
    # Fast regex path
    goal = extract_goal(text)

    # AI fallback for ambiguous inputs
    if goal is None and ai is not None:
        goal = extract_goal_with_ai(text, ai)

    if goal is None:
        return None

    logger.info(f"[GIE] Goal: intent={goal.intent}, who='{goal.who}', what='{goal.what[:40]}'")
    result = execute_goal(goal, ai=ai)
    return result
