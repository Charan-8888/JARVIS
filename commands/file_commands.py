"""
JARVIS – File Commands  (Permission-Gated)
==========================================
All file operations that modify the filesystem require explicit user
permission — mirroring how Antigravity asks before running commands.

Read-only operations (list_directory) are SAFE and auto-approved.
Create operations are LOW risk (prompt once, always-allow OK).
Delete / move operations are HIGH risk (always prompt).
"""

import shutil
from pathlib import Path
from typing import Optional

from utils.helpers import logger
from core.permissions import request_permission, RiskLevel


def _resolve(name: str, base: Optional[Path] = None) -> Path:
    """Resolve to an absolute path. Defaults to Desktop if relative."""
    p = Path(name).expanduser()
    if p.is_absolute():
        return p.resolve()
    desk = Path.home() / "Desktop"
    return (base or desk) / p


# ── Create ────────────────────────────────────────────────

def create_file(name: str, content: str = "") -> str:
    """
    Create a file. Requires LOW permission (always-allow supported).
    Returns the full absolute path on success.
    """
    path     = _resolve(name)
    abs_path = path.resolve()

    if not request_permission(
        f"Create file: {abs_path}",
        RiskLevel.LOW,
        category="file",
        always_allow_key="file::create_file",
    ):
        return f"Cancelled — file creation not approved."

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

        if not path.exists():
            return f"Something went wrong — '{name}' was not created. Check permissions."

        logger.info(f"[File] Created file: {abs_path}")
        return f"File created successfully at: {abs_path}"

    except PermissionError:
        logger.error(f"[File] Permission denied: {path}")
        return "Permission denied. Try a different location, or run JARVIS as administrator."
    except Exception as exc:
        logger.error(f"[File] Create file error: {exc}")
        return f"Sorry, I couldn't create '{name}'. Reason: {exc}"


def create_folder(name: str) -> str:
    """
    Create a folder. Requires LOW permission (always-allow supported).
    Returns the full absolute path on success.
    """
    path     = _resolve(name)
    abs_path = path.resolve()

    if path.exists():
        return f"Folder already exists at: {abs_path}"

    if not request_permission(
        f"Create folder: {abs_path}",
        RiskLevel.LOW,
        category="file",
        always_allow_key="file::create_folder",
    ):
        return "Cancelled — folder creation not approved."

    try:
        path.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            return f"Something went wrong — '{name}' was not created. Check permissions."

        logger.info(f"[File] Created folder: {abs_path}")
        return f"Folder created successfully at: {abs_path}"

    except PermissionError:
        logger.error(f"[File] Permission denied: {path}")
        return "Permission denied. Try a different location, or run JARVIS as administrator."
    except Exception as exc:
        logger.error(f"[File] Create folder error: {exc}")
        return f"Sorry, I couldn't create the folder '{name}'. Reason: {exc}"


# ── Delete ────────────────────────────────────────────────

def delete_file(name: str) -> str:
    """
    Delete a file or folder. Requires HIGH permission (always prompts — no always-allow).
    """
    path = _resolve(name)
    if not path.exists():
        return f"'{name}' does not exist on your Desktop. Try specifying the full path."

    abs_path = path.resolve()

    if not request_permission(
        f"PERMANENTLY DELETE: {abs_path}",
        RiskLevel.HIGH,
        category="file",
    ):
        return "Deletion cancelled."

    try:
        if path.is_dir():
            shutil.rmtree(path)
            logger.info(f"[File] Deleted folder: {abs_path}")
            return f"Folder '{abs_path.name}' deleted successfully."
        else:
            path.unlink()
            logger.info(f"[File] Deleted file: {abs_path}")
            return f"File '{abs_path.name}' deleted successfully."
    except PermissionError:
        return "Permission denied. The file may be open in another application."
    except Exception as exc:
        logger.error(f"[File] Delete error: {exc}")
        return f"Sorry, I couldn't delete '{name}'. Reason: {exc}"


# ── Move / Rename ──────────────────────────────────────────

def move_file(src: str, dst: str) -> str:
    """Move or rename a file/folder. Requires HIGH permission."""
    src_path = _resolve(src)
    dst_path = _resolve(dst)
    if not src_path.exists():
        return f"Source '{src}' does not exist."

    if not request_permission(
        f"Move '{src_path.resolve()}' → '{dst_path.resolve()}'",
        RiskLevel.HIGH,
        category="file",
    ):
        return "Move cancelled."

    try:
        shutil.move(str(src_path), str(dst_path))
        abs_dst = dst_path.resolve()
        logger.info(f"[File] Moved: {src_path} → {abs_dst}")
        return f"Moved '{src_path.name}' to '{abs_dst}'."
    except Exception as exc:
        logger.error(f"[File] Move error: {exc}")
        return f"Sorry, I couldn't move '{src}'. Reason: {exc}"


# ── List ──────────────────────────────────────────────────

def list_directory(path: str = "Desktop") -> str:
    """List files in a directory. SAFE — no permission needed."""
    if path.lower() in ("desktop", ""):
        dir_path = Path.home() / "Desktop"
    else:
        dir_path = _resolve(path)

    if not dir_path.is_dir():
        return f"'{path}' is not a directory."

    abs_path = dir_path.resolve()
    items    = sorted(dir_path.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
    if not items:
        return f"The folder '{abs_path}' is empty."

    lines = []
    for item in items[:20]:
        icon = "📁" if item.is_dir() else "📄"
        lines.append(f"{icon} {item.name}")

    suffix = f" (showing first 20 of {len(items)})" if len(items) > 20 else ""
    return f"Contents of {abs_path}{suffix}:\n" + "\n".join(lines)
