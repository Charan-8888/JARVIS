"""
Tests – Command Execution
Tests system, browser, and file commands using mocked OS calls.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from unittest.mock import patch, MagicMock
from pathlib import Path


class TestSystemCommands:
    def test_get_time_format(self):
        from commands.system_commands import get_time_and_date
        result = get_time_and_date()
        assert "time is" in result.lower()
        assert "today is" in result.lower()

    @patch("subprocess.Popen")
    def test_open_application(self, mock_popen):
        from commands.system_commands import open_application
        result = open_application("notepad")
        mock_popen.assert_called_once()
        assert "notepad" in result.lower() or "opening" in result.lower()

    @patch("subprocess.Popen", side_effect=FileNotFoundError("not found"))
    def test_open_application_fail(self, _):
        from commands.system_commands import open_application
        result = open_application("nonexistentapp123")
        assert "couldn't" in result.lower()

    @patch("psutil.process_iter", return_value=[])
    def test_close_app_not_running(self, _):
        from commands.system_commands import close_application
        result = close_application("notepad")
        assert "no running process" in result.lower()

    @patch("pyautogui.screenshot")
    def test_screenshot(self, mock_shot, tmp_path):
        mock_img = MagicMock()
        mock_shot.return_value = mock_img
        from commands.system_commands import take_screenshot
        result = take_screenshot(save_dir=str(tmp_path))
        mock_img.save.assert_called_once()
        assert "saved" in result.lower()

    @patch("commands.system_commands.confirm_dangerous", return_value=False)
    def test_shutdown_cancelled(self, _):
        from commands.system_commands import shutdown_pc
        result = shutdown_pc()
        assert "cancelled" in result.lower()

    @patch("commands.system_commands.confirm_dangerous", return_value=False)
    def test_restart_cancelled(self, _):
        from commands.system_commands import restart_pc
        result = restart_pc()
        assert "cancelled" in result.lower()


class TestBrowserCommands:
    @patch("webbrowser.open")
    def test_open_url_https(self, mock_open):
        from commands.browser_commands import open_url
        result = open_url("https://google.com")
        mock_open.assert_called_once_with("https://google.com")
        assert "opening" in result.lower()

    @patch("webbrowser.open")
    def test_open_url_auto_https(self, mock_open):
        from commands.browser_commands import open_url
        result = open_url("github.com")
        mock_open.assert_called_once_with("https://github.com")

    @patch("webbrowser.open")
    def test_search_google(self, mock_open):
        from commands.browser_commands import search_web
        result = search_web("Python tutorials", "google")
        assert mock_open.called
        args = mock_open.call_args[0][0]
        assert "google.com/search" in args
        assert "Python" in args or "python" in args.lower()

    @patch("webbrowser.open")
    def test_search_youtube(self, mock_open):
        from commands.browser_commands import search_web
        search_web("lofi music", "youtube")
        args = mock_open.call_args[0][0]
        assert "youtube.com" in args


class TestFileCommands:
    def test_create_file(self, tmp_path):
        from commands.file_commands import create_file
        with patch("commands.file_commands._resolve", return_value=tmp_path / "test.txt"):
            result = create_file("test.txt", content="hello")
        assert (tmp_path / "test.txt").read_text() == "hello"
        assert "created" in result.lower()

    def test_create_folder(self, tmp_path):
        from commands.file_commands import create_folder
        target = tmp_path / "MyFolder"
        with patch("commands.file_commands._resolve", return_value=target):
            result = create_folder("MyFolder")
        assert target.is_dir()
        assert "created" in result.lower()

    def test_delete_file_confirmed(self, tmp_path):
        f = tmp_path / "todelete.txt"
        f.write_text("bye")
        with patch("commands.file_commands._resolve", return_value=f), \
             patch("commands.file_commands.confirm_dangerous", return_value=True):
            from commands.file_commands import delete_file
            result = delete_file("todelete.txt")
        assert not f.exists()
        assert "deleted" in result.lower()

    def test_delete_file_cancelled(self, tmp_path):
        f = tmp_path / "keep.txt"
        f.write_text("safe")
        with patch("commands.file_commands._resolve", return_value=f), \
             patch("commands.file_commands.confirm_dangerous", return_value=False):
            from commands.file_commands import delete_file
            result = delete_file("keep.txt")
        assert f.exists()
        assert "cancelled" in result.lower()

    def test_delete_nonexistent(self, tmp_path):
        p = tmp_path / "ghost.txt"
        with patch("commands.file_commands._resolve", return_value=p):
            from commands.file_commands import delete_file
            result = delete_file("ghost.txt")
        assert "does not exist" in result.lower()

    def test_list_directory(self, tmp_path):
        (tmp_path / "a.txt").write_text("a")
        (tmp_path / "b.txt").write_text("b")
        with patch("commands.file_commands._resolve", return_value=tmp_path):
            from commands.file_commands import list_directory
            result = list_directory(str(tmp_path))
        assert "a.txt" in result
        assert "b.txt" in result
