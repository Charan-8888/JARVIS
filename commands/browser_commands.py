"""
JARVIS – Browser Commands
Open URLs and perform web / YouTube searches.
"""

import webbrowser
import urllib.parse

from utils.helpers import logger


_SEARCH_ENGINES = {
    "google":  "https://www.google.com/search?q={}",
    "youtube": "https://www.youtube.com/results?search_query={}",
    "bing":    "https://www.bing.com/search?q={}",
    "duckduckgo": "https://duckduckgo.com/?q={}",
}


def open_url(url: str) -> str:
    """Open a URL in the default browser."""
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    try:
        webbrowser.open(url)
        logger.info(f"[Browser] Opened URL: {url}")
        return f"Opening {url} in your browser."
    except Exception as exc:
        logger.error(f"[Browser] Failed to open URL '{url}': {exc}")
        return f"Sorry, I couldn't open {url}."


def search_web(query: str, engine: str = "google") -> str:
    """Search the web using the specified search engine."""
    engine = engine.lower()
    template = _SEARCH_ENGINES.get(engine, _SEARCH_ENGINES["google"])
    encoded  = urllib.parse.quote_plus(query)
    url      = template.format(encoded)
    try:
        webbrowser.open(url)
        logger.info(f"[Browser] {engine.title()} search: {query}")
        return f"Searching {engine.title()} for '{query}'."
    except Exception as exc:
        logger.error(f"[Browser] Search failed: {exc}")
        return "Sorry, I couldn't open the browser for that search."
