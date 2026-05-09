"""
JARVIS – Browser Commands  (Permission-Gated)
==============================================
Open URLs and perform web / YouTube searches.
All browser actions require user permission — just like Antigravity.
"""

import webbrowser
import urllib.parse

from utils.helpers import logger
from core.permissions import request_permission, RiskLevel


_SEARCH_ENGINES = {
    "google":    "https://www.google.com/search?q={}",
    "youtube":   "https://www.youtube.com/results?search_query={}",
    "bing":      "https://www.bing.com/search?q={}",
    "duckduckgo":"https://duckduckgo.com/?q={}",
}


def open_url(url: str) -> str:
    """Open a URL in the default browser (requires permission)."""
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    if not request_permission(
        f"Open URL in browser: {url[:80]}",
        RiskLevel.LOW,
        category="browser",
        always_allow_key=f"browser::open_url",
    ):
        return "Cancelled — browser URL open not approved."

    try:
        webbrowser.open(url)
        logger.info(f"[Browser] Opened URL: {url}")
        return f"Opening {url} in your browser."
    except Exception as exc:
        logger.error(f"[Browser] Failed to open URL '{url}': {exc}")
        return f"Sorry, I couldn't open {url}."


def search_web(query: str, engine: str = "google") -> str:
    """Search the web using the specified search engine (requires permission)."""
    engine   = engine.lower()
    template = _SEARCH_ENGINES.get(engine, _SEARCH_ENGINES["google"])
    encoded  = urllib.parse.quote_plus(query)
    url      = template.format(encoded)

    if not request_permission(
        f"Search {engine.title()} for: \"{query[:60]}\"",
        RiskLevel.LOW,
        category="browser",
        always_allow_key=f"browser::search_{engine}",
    ):
        return "Cancelled — web search not approved."

    try:
        webbrowser.open(url)
        logger.info(f"[Browser] {engine.title()} search: {query}")
        return f"Searching {engine.title()} for '{query}'."
    except Exception as exc:
        logger.error(f"[Browser] Search failed: {exc}")
        return "Sorry, I couldn't open the browser for that search."
