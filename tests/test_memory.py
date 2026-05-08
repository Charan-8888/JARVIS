"""
Tests – Memory System
Tests short-term and long-term memory without requiring ChromaDB/GPU.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from unittest.mock import patch, MagicMock


# ── Short-term memory ─────────────────────────────────────
class TestShortTermMemory:
    def setup_method(self):
        from memory.short_term import ShortTermMemory
        self.stm = ShortTermMemory(limit=3)

    def test_add_and_retrieve(self):
        self.stm.add_user("Hello")
        self.stm.add_assistant("Hi there")
        msgs = self.stm.get_messages()
        assert len(msgs) == 2
        assert msgs[0] == {"role": "user", "content": "Hello"}
        assert msgs[1] == {"role": "assistant", "content": "Hi there"}

    def test_sliding_window(self):
        """Old messages should be evicted when limit exceeded."""
        for i in range(5):
            self.stm.add_user(f"user msg {i}")
            self.stm.add_assistant(f"assistant msg {i}")
        msgs = self.stm.get_messages()
        # limit=3 means 6 message slots; only last 6 should remain
        assert len(msgs) <= 6

    def test_clear(self):
        self.stm.add_user("test")
        self.stm.clear()
        assert len(self.stm) == 0
        assert self.stm.get_messages() == []

    def test_get_last_user(self):
        self.stm.add_user("first")
        self.stm.add_assistant("reply")
        self.stm.add_user("second")
        assert self.stm.get_last_user() == "second"

    def test_repr(self):
        self.stm.add_user("hi")
        assert "ShortTermMemory" in repr(self.stm)


# ── Long-term memory (JSON fallback mode) ─────────────────
class TestLongTermMemoryJSON:
    """
    Tests LongTermMemory using its JSON fallback (no ChromaDB required).
    We patch MemoryDB.available to False.
    """

    def setup_method(self, tmp_path=None):
        import tempfile
        self._tmpdir = tempfile.mkdtemp()
        # Patch the data path and disable ChromaDB
        import config.settings as cfg
        cfg.DATA_DIR = type("P", (), {"__truediv__": lambda s, o: __import__("pathlib").Path(self._tmpdir) / o})()

    def _make_ltm(self):
        with patch("memory.memory_db.MemoryDB._init"), \
             patch("memory.memory_db.MemoryDB.available", new_callable=lambda: property(lambda self: False)):
            from memory.long_term import LongTermMemory
            ltm = LongTermMemory.__new__(LongTermMemory)
            ltm._db = MagicMock()
            ltm._db.available = False
            ltm._json = {}
            ltm._json_path = __import__("pathlib").Path(self._tmpdir) / "ltm.json"
            # Monkey-patch save/load to use our path
            import json

            def _save():
                ltm._json_path.write_text(json.dumps(ltm._json, indent=2), encoding="utf-8")

            def _load():
                if ltm._json_path.exists():
                    ltm._json = json.loads(ltm._json_path.read_text(encoding="utf-8"))

            ltm._save_json = _save
            ltm._load_json = _load
            return ltm

    def test_remember_and_recall(self):
        ltm = self._make_ltm()
        ltm.remember("name", "Alex")
        results = ltm.recall("name")
        assert any("Alex" in r for r in results)

    def test_forget(self):
        ltm = self._make_ltm()
        ltm.remember("city", "Hyderabad")
        ltm.forget("city")
        assert "city" not in ltm._json

    def test_list_all(self):
        ltm = self._make_ltm()
        ltm.remember("color", "blue")
        ltm.remember("pet", "dog")
        all_mem = ltm.list_all()
        assert "color" in all_mem
        assert "pet" in all_mem

    def test_recall_empty(self):
        ltm = self._make_ltm()
        results = ltm.recall("nonexistent topic xyz")
        assert results == []
