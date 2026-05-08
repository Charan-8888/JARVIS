"""
Tests – Code & Search Commands
Verifies code detection, block extraction, and search routing.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from unittest.mock import patch


class TestCodeCommands:
    def test_is_code_request_write(self):
        from commands.code_commands import is_code_request
        assert is_code_request("write a Python function to sort a list")

    def test_is_code_request_debug(self):
        from commands.code_commands import is_code_request
        assert is_code_request("fix this code bug in my function")

    def test_not_code_request(self):
        from commands.code_commands import is_code_request
        assert not is_code_request("what is the capital of France")

    def test_detect_language_python(self):
        from commands.code_commands import detect_language
        assert detect_language("write a function in Python") == "python"

    def test_detect_language_default(self):
        from commands.code_commands import detect_language
        # no language mentioned → default python
        assert detect_language("write a sorting algorithm") == "python"

    def test_extract_code_blocks(self):
        from commands.code_commands import extract_code_blocks
        response = "Here is the code:\n```python\nprint('hello')\n```"
        blocks = extract_code_blocks(response)
        assert len(blocks) == 1
        assert blocks[0]["language"] == "python"
        assert "print" in blocks[0]["code"]

    def test_extract_no_blocks(self):
        from commands.code_commands import extract_code_blocks
        assert extract_code_blocks("No code here.") == []

    def test_build_code_prompt_contains_task(self):
        from commands.code_commands import build_code_prompt
        prompt = build_code_prompt("write a bubble sort in Python")
        assert "bubble sort" in prompt.lower()
        assert "python" in prompt.lower()

    def test_save_code_to_file(self, tmp_path):
        desktop = tmp_path / "Desktop"
        desktop.mkdir()
        with patch("pathlib.Path.home", return_value=tmp_path):
            from commands.code_commands import save_code_to_file
            path = save_code_to_file("print('hello')", "python", "test_output.py")
        assert path.endswith(".py")
        assert (desktop / "test_output.py").exists()


class TestSearchCommands:
    def test_is_search_request_news(self):
        from commands.search_commands import is_search_request
        assert is_search_request("what is the latest news today")

    def test_is_search_request_weather(self):
        from commands.search_commands import is_search_request
        assert is_search_request("weather in Mumbai")

    def test_not_search_request(self):
        from commands.search_commands import is_search_request
        assert not is_search_request("open notepad")

    @patch("urllib.request.urlopen")
    def test_instant_answer_abstract(self, mock_urlopen):
        import json
        from io import BytesIO
        from commands.search_commands import instant_answer

        payload = json.dumps({
            "AbstractText": "Python is a high-level programming language. It is widely used.",
            "Answer": "",
            "Definition": "",
        }).encode()
        mock_urlopen.return_value.__enter__ = lambda s: s
        mock_urlopen.return_value.__exit__ = lambda s, *a: None
        mock_urlopen.return_value.read = lambda: payload

        result = instant_answer("What is Python")
        assert result is not None
        assert "python" in result.lower()

    @patch("urllib.request.urlopen", side_effect=Exception("offline"))
    def test_instant_answer_offline(self, _):
        from commands.search_commands import instant_answer
        result = instant_answer("test query")
        assert result is None


class TestReasoningCodeSearch:
    """Verify reasoning engine routes code/search intents correctly."""

    def test_code_intent(self):
        from brain.reasoning import ReasoningEngine
        r = ReasoningEngine()
        i = r.classify("write a Python function to reverse a string")
        assert i.type == "code"

    def test_search_intent(self):
        from brain.reasoning import ReasoningEngine
        r = ReasoningEngine()
        i = r.classify("what is the latest news today")
        assert i.type == "search"
