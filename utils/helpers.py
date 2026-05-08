"""
JARVIS – Utility Helpers
Logging, confirmation prompts, text formatting, and misc utilities.
"""

import re
import logging
import sys
from datetime import datetime
from pathlib import Path

from rich.console import Console
from rich.logging import RichHandler
from rich.prompt import Confirm
from rich.text import Text
from rich import print as rprint

from config.settings import LOG_LEVEL, LOG_DIR, CONFIRM_DANGEROUS

# ── Shared Rich console ───────────────────────────────────
console = Console()

# ── Logging setup ─────────────────────────────────────────
def _setup_logging() -> logging.Logger:
    log_file = LOG_DIR / f"jarvis_{datetime.now().strftime('%Y%m%d')}.log"

    logging.basicConfig(
        level=getattr(logging, LOG_LEVEL, logging.INFO),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        handlers=[
            RichHandler(
                console=console,
                rich_tracebacks=True,
                show_path=False,
                markup=True,
            ),
            logging.FileHandler(log_file, encoding="utf-8"),
        ],
    )
    return logging.getLogger("JARVIS")


logger = _setup_logging()


# ── Banner ────────────────────────────────────────────────
def print_banner() -> None:
    """Print the JARVIS startup banner."""
    banner = """
[bold cyan]
     ██╗ █████╗ ██████╗ ██╗   ██╗██╗███████╗
     ██║██╔══██╗██╔══██╗██║   ██║██║██╔════╝
     ██║███████║██████╔╝██║   ██║██║███████╗
██   ██║██╔══██║██╔══██╗╚██╗ ██╔╝██║╚════██║
╚█████╔╝██║  ██║██║  ██║ ╚████╔╝ ██║███████║
 ╚════╝ ╚═╝  ╚═╝╚═╝  ╚═╝  ╚═══╝  ╚═╝╚══════╝
[/bold cyan]
[dim]Just A Rather Very Intelligent System[/dim]
[bold green]  Fully Local · Always Private · Always Ready[/bold green]
"""
    console.print(banner)


# ── Confirmation prompt ───────────────────────────────────
def confirm_dangerous(action: str) -> bool:
    """
    Ask the user to confirm a potentially destructive action.
    Returns True if confirmed, False if denied.
    If CONFIRM_DANGEROUS is disabled in settings, always returns True.
    """
    if not CONFIRM_DANGEROUS:
        return True

    console.print(
        f"\n[bold yellow]⚠  DANGEROUS ACTION:[/bold yellow] [white]{action}[/white]"
    )
    return Confirm.ask("[bold red]Are you sure you want to proceed?[/bold red]")


# ── Text formatting ───────────────────────────────────────
_MARKDOWN_RE = re.compile(
    r"(\*{1,3}|_{1,3}|`{1,3}|~~|#+\s|>\s|\[.*?\]\(.*?\)|\!\[.*?\]\(.*?\))"
)


def strip_markdown(text: str) -> str:
    """
    Remove common markdown syntax so TTS reads clean text.
    Also removes bullet points and excess whitespace.
    """
    text = _MARKDOWN_RE.sub("", text)
    # Remove leading dashes / bullets
    text = re.sub(r"^\s*[-*•]\s+", "", text, flags=re.MULTILINE)
    # Collapse multiple blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def format_response(text: str) -> str:
    """Return TTS-friendly version of a response."""
    return strip_markdown(text)


# ── Timing ────────────────────────────────────────────────
class Timer:
    """Context manager for measuring elapsed time."""

    def __enter__(self):
        self._start = datetime.now()
        return self

    def __exit__(self, *_):
        self.elapsed = (datetime.now() - self._start).total_seconds()

    def __str__(self) -> str:
        return f"{self.elapsed:.2f}s"


# ── Status helpers ────────────────────────────────────────
def status(msg: str) -> None:
    console.print(f"[bold blue]›[/bold blue] {msg}")


def success(msg: str) -> None:
    console.print(f"[bold green]✓[/bold green] {msg}")


def warn(msg: str) -> None:
    console.print(f"[bold yellow]⚠[/bold yellow]  {msg}")


def error(msg: str) -> None:
    console.print(f"[bold red]✗[/bold red] {msg}")
