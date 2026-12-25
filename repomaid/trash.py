from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QFile


def move_to_trash(path: Path) -> Path | None:
    """Move a file or directory to the system trash using Qt and return its new path."""
    source = Path(path).expanduser().resolve()
    if not source.exists():
        raise FileNotFoundError(f"Path does not exist: {source}")

    result = QFile.moveToTrash(str(source))
    if isinstance(result, tuple):
        moved, trash_path = result
    else:
        moved, trash_path = bool(result), ""
    if not moved:
        raise OSError(f"Failed to move path to trash: {source}")
    return Path(trash_path) if trash_path else None
