from __future__ import annotations

import errno
import os
import shutil
from datetime import datetime
from pathlib import Path
from urllib.parse import quote


def trash_directory() -> Path:
    data_home = os.environ.get("XDG_DATA_HOME")
    base = Path(data_home) if data_home else Path.home() / ".local" / "share"
    return base / "Trash"


def move_to_trash(path: Path) -> Path:
    """Move a file or directory to the freedesktop.org trash and return its new path."""
    source = Path(path).expanduser().resolve()
    if not source.exists():
        raise FileNotFoundError(f"Path does not exist: {source}")

    trash_root = trash_directory()
    files_directory = trash_root / "files"
    info_directory = trash_root / "info"
    files_directory.mkdir(parents=True, exist_ok=True)
    info_directory.mkdir(parents=True, exist_ok=True)

    base_name = source.name or "deleted"
    candidate = base_name
    counter = 1
    while (files_directory / candidate).exists() or (
        info_directory / f"{candidate}.trashinfo"
    ).exists():
        counter += 1
        candidate = f"{base_name}.{counter}"

    destination = files_directory / candidate
    info_path = info_directory / f"{candidate}.trashinfo"
    deletion_date = datetime.now().astimezone().strftime("%Y-%m-%dT%H:%M:%S")
    info_content = f"[Trash Info]\nPath={quote(str(source))}\nDeletionDate={deletion_date}\n"
    info_path.write_text(info_content, encoding="utf-8")
    try:
        try:
            source.rename(destination)
        except OSError as error:
            if error.errno == errno.EXDEV:
                shutil.move(str(source), str(destination))
            else:
                raise
    except Exception:
        info_path.unlink(missing_ok=True)
        raise
    return destination
