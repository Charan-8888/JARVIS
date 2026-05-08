"""
JARVIS – Memory Database (ChromaDB)
Manages the ChromaDB client and collections for long-term semantic memory.
"""

from pathlib import Path
from typing import Optional

from config.settings import CHROMA_DB_PATH, EMBEDDING_MODEL
from utils.helpers import logger


COLLECTION_NAME = "jarvis_memory"


class MemoryDB:
    """
    Wraps ChromaDB to provide a persistent vector store for JARVIS memories.
    Uses sentence-transformers for local, offline embeddings.
    """

    def __init__(self) -> None:
        self._client     = None
        self._collection = None
        self._ef         = None
        self._available  = False
        self._init()

    def _init(self) -> None:
        try:
            import chromadb
            from chromadb.utils import embedding_functions

            self._client = chromadb.PersistentClient(path=str(CHROMA_DB_PATH))

            self._ef = embedding_functions.SentenceTransformerEmbeddingFunction(
                model_name=EMBEDDING_MODEL
            )

            self._collection = self._client.get_or_create_collection(
                name=COLLECTION_NAME,
                embedding_function=self._ef,
                metadata={"hnsw:space": "cosine"},
            )

            self._available = True
            logger.info(f"[MemDB] ChromaDB ready. Collection '{COLLECTION_NAME}' has {self._collection.count()} entries.")

        except ImportError as exc:
            logger.warning(f"[MemDB] ChromaDB/sentence-transformers not available: {exc}. Long-term memory disabled.")
        except Exception as exc:
            logger.error(f"[MemDB] Init failed: {exc}. Long-term memory disabled.")

    # ── Public API ─────────────────────────────────────────
    @property
    def available(self) -> bool:
        return self._available

    def add(self, doc_id: str, text: str, metadata: Optional[dict] = None) -> None:
        if not self._available:
            return
        self._collection.upsert(
            ids=[doc_id],
            documents=[text],
            metadatas=[metadata or {}],
        )

    def query(self, query_text: str, n_results: int = 3) -> list[str]:
        """Return the top-n most semantically similar stored documents."""
        if not self._available:
            return []
        try:
            results = self._collection.query(
                query_texts=[query_text],
                n_results=min(n_results, self._collection.count() or 1),
            )
            docs = results.get("documents", [[]])[0]
            return [d for d in docs if d]
        except Exception as exc:
            logger.error(f"[MemDB] Query error: {exc}")
            return []

    def delete(self, doc_id: str) -> None:
        if not self._available:
            return
        try:
            self._collection.delete(ids=[doc_id])
        except Exception as exc:
            logger.error(f"[MemDB] Delete error: {exc}")

    def count(self) -> int:
        if not self._available:
            return 0
        return self._collection.count()
