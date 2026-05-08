"""
Tests for JARVIS built-in plugins.
Covers: calculator, timer, clipboard, system_info, jokes, and plugin dispatch.
All system calls (psutil, pyperclip, TTS) are mocked.
"""

import pytest
from unittest.mock import MagicMock, patch
import re


# ── Plugin registry reset between tests ───────────────────

import plugins as _plugin_mod

@pytest.fixture(autouse=True)
def clear_registry():
    """Isolate each test from plugin side-effects."""
    original = list(_plugin_mod._REGISTRY)
    yield
    _plugin_mod._REGISTRY[:] = original


# ═══════════════════════════════════════════════════════════
# Calculator plugin
# ═══════════════════════════════════════════════════════════

from plugins.calculator import _evaluate, _preprocess, _format_result, handle_calculator


class TestCalculatorEval:
    def test_addition(self):          assert _evaluate("2 + 3") == 5
    def test_subtraction(self):       assert _evaluate("10 - 4") == 6
    def test_multiplication(self):    assert _evaluate("6 * 7") == 42
    def test_division(self):          assert _evaluate("10 / 4") == 2.5
    def test_power(self):             assert _evaluate("2 ** 8") == 256
    def test_floor_div(self):         assert _evaluate("10 // 3") == 3
    def test_modulo(self):            assert _evaluate("10 % 3") == 1
    def test_sqrt(self):              assert _evaluate("sqrt(144)") == 12.0
    def test_nested(self):            assert _evaluate("(2 + 3) * 4") == 20
    def test_unary_neg(self):         assert _evaluate("-5 + 10") == 5

    def test_division_by_zero(self):
        with pytest.raises(ZeroDivisionError):
            _evaluate("1 / 0")

    def test_unsafe_import_blocked(self):
        with pytest.raises(Exception):
            _evaluate("__import__('os')")


class TestCalculatorPreprocess:
    def test_percentage_of(self):
        result = _preprocess("15% of 200")
        assert "15" in result and "200" in result

    def test_square_root(self):
        result = _preprocess("square root of 144")
        assert "sqrt" in result and "144" in result

    def test_power_of(self):
        result = _preprocess("2 to the power of 8")
        assert "**" in result

    def test_strips_question_words(self):
        result = _preprocess("what is 5 + 5")
        assert "what" not in result


class TestCalculatorFormatResult:
    def test_int_result(self):        assert _format_result(42.0) == "42"
    def test_float_result(self):      assert "." in _format_result(3.14159)
    def test_large_int(self):         assert _format_result(1000000.0) == "1000000"


class TestCalculatorHandler:
    def _match(self, text):
        return re.search(r".", text)   # dummy match object

    def test_simple_addition(self):
        result = handle_calculator("calculate 5 + 3", self._match("x"))
        assert "8" in result

    def test_multiplication(self):
        result = handle_calculator("what is 6 * 7", self._match("x"))
        assert "42" in result

    def test_sqrt(self):
        result = handle_calculator("square root of 144", self._match("x"))
        assert "12" in result

    def test_percentage(self):
        result = handle_calculator("what is 50% of 200", self._match("x"))
        assert "100" in result

    def test_division_by_zero_message(self):
        result = handle_calculator("calculate 1 / 0", self._match("x"))
        assert "zero" in result.lower()

    def test_empty_expression(self):
        result = handle_calculator("calculate", self._match("x"))
        assert "expression" in result.lower()


# ═══════════════════════════════════════════════════════════
# Timer plugin
# ═══════════════════════════════════════════════════════════

from plugins.timer import _parse_duration, handle_timer_set, handle_timer_cancel, _timers


class TestTimerParseDuration:
    def test_minutes(self):      assert _parse_duration("5 minutes") == 300
    def test_seconds(self):      assert _parse_duration("30 seconds") == 30
    def test_hours(self):        assert _parse_duration("1 hour") == 3600
    def test_mixed(self):        assert _parse_duration("1 hour 30 minutes") == 5400
    def test_short_form_m(self): assert _parse_duration("5m") == 300
    def test_short_form_s(self): assert _parse_duration("45s") == 45
    def test_no_duration(self):  assert _parse_duration("set a timer") == 0


class TestTimerSet:
    def _match(self, text):
        return re.search(r".", text)

    @patch("plugins.timer._timers", {})
    @patch("threading.Timer")
    def test_sets_timer(self, mock_timer_cls):
        mock_t = MagicMock()
        mock_timer_cls.return_value = mock_t
        result = handle_timer_set("set a timer for 5 minutes", self._match("x"))
        assert "5 minute" in result
        mock_t.start.assert_called_once()

    def test_no_duration_gives_error(self):
        result = handle_timer_set("set a timer", self._match("x"))
        assert "duration" in result.lower() or "couldn't" in result.lower()

    def test_too_long_rejected(self):
        result = handle_timer_set("set a timer for 48 hours", self._match("x"))
        assert "too long" in result.lower()


class TestTimerCancel:
    def _match(self, text):
        return re.search(r".", text)

    def test_cancel_no_timer(self):
        _timers.clear()
        result = handle_timer_cancel("cancel timer", self._match("x"))
        assert "no active" in result.lower()

    @patch("plugins.timer._timers")
    def test_cancel_active_timer(self, mock_timers):
        mock_t = MagicMock()
        mock_timers.__contains__ = MagicMock(return_value=True)
        mock_timers.pop = MagicMock(return_value=mock_t)
        result = handle_timer_cancel("cancel timer", self._match("x"))
        mock_t.cancel.assert_called_once()
        assert "cancel" in result.lower()


# ═══════════════════════════════════════════════════════════
# Clipboard plugin
# ═══════════════════════════════════════════════════════════

from plugins.clipboard import handle_clipboard_read, handle_clipboard_write, handle_clipboard_clear


class TestClipboard:
    def _match(self, text="x"):
        return re.search(r"(x)", text)

    @patch("plugins.clipboard._CLIP_OK", True)
    @patch("plugins.clipboard.pyperclip")
    def test_read_returns_content(self, mock_clip):
        mock_clip.paste.return_value = "hello world"
        result = handle_clipboard_read("what is in my clipboard", self._match())
        assert "hello world" in result

    @patch("plugins.clipboard._CLIP_OK", True)
    @patch("plugins.clipboard.pyperclip")
    def test_read_empty_clipboard(self, mock_clip):
        mock_clip.paste.return_value = ""
        result = handle_clipboard_read("clipboard content", self._match())
        assert "empty" in result.lower()

    @patch("plugins.clipboard._CLIP_OK", True)
    @patch("plugins.clipboard.pyperclip")
    def test_write_copies_text(self, mock_clip):
        mock_clip.paste.return_value = ""
        m = re.search(r"copy (.+) to clipboard", "copy hello world to clipboard")
        result = handle_clipboard_write("copy hello world to clipboard", m)
        mock_clip.copy.assert_called_once_with("hello world")
        assert "copied" in result.lower()

    @patch("plugins.clipboard._CLIP_OK", True)
    @patch("plugins.clipboard.pyperclip")
    def test_clear_clipboard(self, mock_clip):
        mock_clip.paste.return_value = ""
        result = handle_clipboard_clear("clear clipboard", self._match())
        mock_clip.copy.assert_called_once_with("")
        assert "clear" in result.lower()

    @patch("plugins.clipboard._CLIP_OK", False)
    def test_unavailable_returns_message(self):
        result = handle_clipboard_read("what is in clipboard", self._match())
        assert "pyperclip" in result.lower() or "not available" in result.lower()


# ═══════════════════════════════════════════════════════════
# System info plugin
# ═══════════════════════════════════════════════════════════

from plugins.system_info import handle_system_info


class TestSystemInfo:
    def _match(self, text="x"):
        return re.search(r".", text)

    @patch("plugins.system_info.psutil")
    def test_cpu_info(self, mock_psutil):
        mock_psutil.cpu_percent.return_value = 35.5
        mock_psutil.cpu_freq.return_value = MagicMock(current=3200)
        mock_psutil.cpu_count.return_value = 8
        result = handle_system_info("cpu usage", self._match())
        assert "35.5" in result
        assert "CPU" in result

    @patch("plugins.system_info.psutil")
    def test_ram_info(self, mock_psutil):
        vm = MagicMock()
        vm.used = 8e9; vm.total = 16e9; vm.percent = 50.0
        mock_psutil.virtual_memory.return_value = vm
        result = handle_system_info("ram usage", self._match())
        assert "8.0 GB" in result or "RAM" in result

    @patch("plugins.system_info.psutil")
    def test_disk_info(self, mock_psutil):
        du = MagicMock()
        du.used = 200e9; du.total = 500e9; du.free = 300e9
        mock_psutil.disk_usage.return_value = du
        result = handle_system_info("disk space", self._match())
        assert "Disk" in result


# ═══════════════════════════════════════════════════════════
# Jokes plugin
# ═══════════════════════════════════════════════════════════

from plugins.jokes import handle_joke, _JOKES


class TestJokes:
    def _match(self, text="x"):
        return re.search(r".", text)

    def test_returns_a_joke(self):
        result = handle_joke("tell me a joke", self._match())
        assert result in _JOKES

    def test_joke_is_nonempty(self):
        result = handle_joke("joke please", self._match())
        assert len(result) > 5


# ═══════════════════════════════════════════════════════════
# Plugin dispatch system
# ═══════════════════════════════════════════════════════════

from plugins import plugin, dispatch, list_plugins, _REGISTRY


class TestPluginDispatch:
    def test_registered_plugin_matches(self):
        @plugin(name="test_greet", patterns=[r"\bhello world\b"], priority=1)
        def _handler(text, match):
            return "Hi there!"

        result = dispatch("hello world")
        assert result == "Hi there!"

    def test_no_match_returns_none(self):
        result = dispatch("zzz_no_match_zzz_xyz")
        assert result is None

    def test_priority_ordering(self):
        results = []

        @plugin(name="low_priority", patterns=[r"\btest_order\b"], priority=90)
        def _low(text, match):
            results.append("low")
            return "low"

        @plugin(name="high_priority", patterns=[r"\btest_order\b"], priority=1)
        def _high(text, match):
            results.append("high")
            return "high"

        result = dispatch("test_order")
        assert result == "high"

    def test_list_plugins_returns_dicts(self):
        @plugin(name="meta_test", patterns=[r"meta"], description="Test plugin")
        def _h(text, match): return "ok"

        listing = list_plugins()
        names = [e["name"] for e in listing]
        assert "meta_test" in names

    def test_plugin_exception_returns_error_string(self):
        @plugin(name="bad_plugin", patterns=[r"\bbad_plugin_trigger\b"], priority=1)
        def _bad(text, match):
            raise ValueError("boom")

        result = dispatch("bad_plugin_trigger")
        assert "error" in result.lower() or "bad_plugin" in result.lower()
