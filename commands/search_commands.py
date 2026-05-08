"""
JARVIS – Internet Search (optional, requires internet)
Uses DuckDuckGo Instant Answers API — no API key needed.
Falls back gracefully when offline.
"""

import re
import json
import urllib.parse
import urllib.request
from typing import Optional

from utils.helpers import logger


_DDG_INSTANT = "https://api.duckduckgo.com/?q={}&format=json&no_redirect=1&skip_disambig=1"
_DDG_SEARCH  = "https://html.duckduckgo.com/html/?q={}"
_TIMEOUT     = 5   # seconds


def instant_answer(query: str) -> Optional[str]:
    """
    Try DuckDuckGo Instant Answer API.
    Returns a short factual answer or None if not found.
    """
    try:
        url = _DDG_INSTANT.format(urllib.parse.quote_plus(query))
        with urllib.request.urlopen(url, timeout=_TIMEOUT) as resp:
            data = json.loads(resp.read().decode())

        # Try Abstract first (Wikipedia-backed)
        abstract = (data.get("AbstractText") or "").strip()
        if abstract:
            # Truncate to ~3 sentences for TTS
            sentences = re.split(r"(?<=[.!?])\s+", abstract)
            return " ".join(sentences[:3])

        # Try Answer field (direct facts, e.g. "What is 2+2")
        answer = (data.get("Answer") or "").strip()
        if answer:
            return answer

        # Try Definition
        definition = (data.get("Definition") or "").strip()
        if definition:
            return definition

        return None

    except Exception as exc:
        logger.debug(f"[Search] Instant answer failed: {exc}")
        return None


def web_search(query: str) -> str:
    """
    Search the web and return the best answer available.
    1. Try DuckDuckGo Instant Answer (zero-click API)
    2. Fall back to opening browser if no answer found
    """
    logger.info(f"[Search] Querying: {query}")

    answer = instant_answer(query)
    if answer:
        logger.info(f"[Search] Got instant answer.")
        return f"Here's what I found: {answer}"

    # No instant answer — open the browser as fallback
    from commands.browser_commands import search_web as browser_search
    browser_search(query, engine="duckduckgo")
    return f"I couldn't find a quick answer, so I've opened a DuckDuckGo search for '{query}' in your browser."


def is_search_request(text: str) -> bool:
    """
    Returns True if the query looks like it needs an internet search
    (current events, news, live data, etc.)
    """
    patterns = [
        r"\b(latest|recent|current|today|news|now|live|trending)\b",
        r"\b(who (is|was|won|leads)|what (is|are) the (latest|current|score))\b",
        r"\b(price of|weather in|stock|cryptocurrency)\b",
        r"\bsearch (the web|online|internet) for\b",
    ]
    return any(re.search(p, text, re.I) for p in patterns)
