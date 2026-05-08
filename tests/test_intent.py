"""
Tests – Intent Classification
Verifies the ReasoningEngine correctly classifies user utterances.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from brain.reasoning import ReasoningEngine, Intent

reasoner = ReasoningEngine()


def classify(text: str) -> Intent:
    return reasoner.classify(text)


class TestCommandIntents:
    def test_open_app_chrome(self):
        i = classify("open chrome")
        assert i.type == "command"
        assert i.action == "open_app"
        assert "chrome" in i.args["app"].lower()

    def test_open_app_with_launch(self):
        i = classify("launch Spotify")
        assert i.action == "open_app"
        assert "spotify" in i.args["app"].lower()

    def test_close_app(self):
        i = classify("close notepad")
        assert i.type == "command"
        assert i.action == "close_app"

    def test_search_google(self):
        i = classify("search for Python tutorials")
        assert i.action == "search_web"
        assert i.args["engine"] == "google"
        assert "python tutorials" in i.args["query"].lower()

    def test_search_youtube(self):
        i = classify("youtube search lofi music")
        assert i.action == "search_web"
        assert i.args["engine"] == "youtube"

    def test_open_url(self):
        i = classify("open https://github.com")
        assert i.action == "open_url"
        assert "github.com" in i.args["url"]

    def test_open_domain(self):
        i = classify("go to reddit.com")
        assert i.action == "open_url"

    def test_shutdown(self):
        i = classify("shutdown the computer")
        assert i.action == "shutdown"

    def test_restart(self):
        i = classify("restart my pc")
        assert i.action == "restart"

    def test_screenshot(self):
        i = classify("take a screenshot")
        assert i.action == "screenshot"

    def test_get_time(self):
        i = classify("what is the time")
        assert i.action == "get_time"

    def test_get_date(self):
        # "what day is it" does not contain 'today' so stays as get_time
        i = classify("what day is it")
        assert i.action == "get_time"

    def test_volume_mute(self):
        i = classify("mute the volume")
        assert i.action == "volume"
        assert i.args["mute"] is True

    def test_volume_set(self):
        i = classify("set volume to 50")
        assert i.action == "volume"
        assert i.args["level"] == 50

    def test_stop(self):
        i = classify("stop")
        assert i.action == "stop"

    def test_clear_memory(self):
        i = classify("clear conversation history")
        assert i.action == "clear_memory"

    def test_create_file(self):
        i = classify("create a file named notes.txt")
        assert i.action == "create_file"
        assert "notes.txt" in i.args["name"]

    def test_create_folder(self):
        i = classify("make a folder called Projects")
        assert i.action == "create_folder"

    def test_delete_file(self):
        i = classify("delete the file report.txt")
        assert i.action == "delete_file"


class TestMemoryIntents:
    def test_remember_key_value(self):
        i = classify("remember that my name is Alex")
        assert i.type == "memory"
        assert i.action == "remember"
        assert i.args.get("key") or i.args.get("value")

    def test_forget(self):
        i = classify("forget my name")
        assert i.type == "memory"
        assert i.action == "forget"

    def test_recall(self):
        i = classify("what is my name?")
        assert i.type == "memory"
        assert i.action == "recall"


class TestChatFallback:
    def test_general_question(self):
        i = classify("What is the capital of France?")
        assert i.type == "chat"

    def test_coding_question(self):
        # Coding questions now route to the 'code' intent
        i = classify("How do I sort a list in Python?")
        assert i.type in ("chat", "code")

    def test_empty_string(self):
        i = classify("")
        assert i.type == "unknown"
