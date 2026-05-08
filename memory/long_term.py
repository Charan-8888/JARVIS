"""
JARVIS – Long-Term Memory
Persists user preferences, named facts, and past conversation summaries.
Uses ChromaDB for semantic recall; JSON fallback when ChromaDB is unavailable.
"""

import json
import hashlib
import time
from functools import lru_cache
from itertools import islice
from pathlib import Path
from typing import Optional, List

from memory.memory_db import MemoryDB
from config.settings import DATA_DIR
from utils.helpers import logger

_JSON_FALLBACK = DATA_DIR / "long_term_memory.json"


class LongTermMemory:
    """
    API:
        remember(key, value)  – store a fact
        recall(query)         – semantic search, returns list of relevant facts
        forget(key)           – remove a specific fact
        list_all()            – dump all stored facts
    """

    def __init__(self) -> None:
        self._db   = MemoryDB()
        self._json: dict = {}

        if not self._db.available:
            self._load_json()

    # ── Write ──────────────────────────────────────────────
    def remember(self, key: str, value: str) -> None:
        """
        Store a fact.  key is a short label (e.g. "user_name"),
        value is the human-readable content.
        """
        doc_id   = self._make_id(key)
        text     = f"{key}: {value}"
        metadata = {"key": key, "value": value, "timestamp": time.time()}

        if self._db.available:
            self._db.add(doc_id, text, metadata)
            logger.info(f"[LTM] Stored → {key}: {value}")
        else:
            self._json[key] = {"value": value, "timestamp": time.time()}
            self._save_json()
            logger.info(f"[LTM] Stored (JSON) → {key}: {value}")

    # ── Read ───────────────────────────────────────────────
    def recall(self, query: str, n: int = 3) -> List[str]:
        """
        Return up to n facts most relevant to the query.
        Results are cached per (query, n) pair for the session lifetime—
        same question never triggers a second ChromaDB round-trip. O(1) on hit.
        Falls back to a memory-efficient generator search in JSON mode.
        """
        if self._db.available:
            results = _recall_cache(self._db, query, n)
            logger.debug(f"[LTM] Recall '{query}' → {results}")
            return results

        # JSON keyword fallback — generator avoids building full list in memory
        q = query.lower()
        gen = (
            f"{k}: {v['value']}"
            for k, v in self._json.items()
            if q in k.lower() or q in v["value"].lower()
        )
        return list(islice(gen, n))

    def forget(self, key: str) -> None:
        """Remove a fact by key."""
        doc_id = self._make_id(key)
        if self._db.available:
            self._db.delete(doc_id)
        else:
            self._json.pop(key, None)
            self._save_json()
        logger.info(f"[LTM] Forgot → {key}")

    def list_all(self) -> dict:
        """Return all stored key-value pairs as a dict."""
        if not self._db.available:
            return {k: v["value"] for k, v in self._json.items()}
        # Retrieve raw collection (limited to 100 entries for display)
        try:
            results = self._db._collection.get(limit=100)
            out = {}
            for meta in (results.get("metadatas") or []):
                if meta:
                    out[meta.get("key", "?")] = meta.get("value", "")
            return out
        except Exception:
            return {}

    # ── Helpers ────────────────────────────────────────────
    @staticmethod
    def _make_id(key: str) -> str:
        return hashlib.md5(key.lower().encode()).hexdigest()

    def _load_json(self) -> None:
        if _JSON_FALLBACK.exists():
            try:
                self._json = json.loads(_JSON_FALLBACK.read_text(encoding="utf-8"))
                logger.info(f"[LTM] Loaded {len(self._json)} entries from JSON.")
            except Exception as exc:
                logger.error(f"[LTM] Failed to load JSON: {exc}")

    def _save_json(self) -> None:
        _JSON_FALLBACK.parent.mkdir(parents=True, exist_ok=True)
        _JSON_FALLBACK.write_text(
            json.dumps(self._json, indent=2, ensure_ascii=False), encoding="utf-8"
        )


# ── Module-level cached recall (bypasses instance method lru_cache limitation) ──
@lru_cache(maxsize=64)
def _recall_cache(db: "MemoryDB", query: str, n: int) -> tuple:
    """
    Cached ChromaDB query. Returns a tuple (hashable for lru_cache).
    Cache key = (db identity, query string, n). Invalidated on new session.
    """
    return tuple(db.query(query, n_results=n))
