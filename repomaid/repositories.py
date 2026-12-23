from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from os import scandir
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Repository:
    path: Path
    modified_at: datetime

    @property
    def name(self) -> str:
        return self.path.name


def find_repositories(root: Path, *, max_depth: int = 1) -> list[Repository]:
    """Find Git repositories under *root*, searching up to *max_depth* levels deep."""
    root = root.expanduser().resolve()
    if not root.is_dir():
        raise NotADirectoryError(f"Not a directory: {root}")

    repositories: list[Repository] = []
    _scan(root, depth=0, max_depth=max_depth, repositories=repositories)
    repositories.sort(key=lambda repository: repository.modified_at, reverse=True)
    return repositories


def _scan(directory: Path, *, depth: int, max_depth: int, repositories: list[Repository]) -> None:
    try:
        git_marker = directory / ".git"
        modified_at = git_marker.stat().st_mtime
    except OSError:
        modified_at = None

    if modified_at is not None:
        timestamp = datetime.fromtimestamp(modified_at).astimezone()
        repositories.append(Repository(directory, timestamp))
        return

    if depth >= max_depth:
        return

    try:
        with scandir(directory) as entries:
            children = sorted(entries, key=lambda entry: entry.name)
    except OSError:
        return

    for entry in children:
        if entry.name.startswith("."):
            continue
        try:
            if entry.is_dir(follow_symlinks=False):
                _scan(
                    Path(entry.path),
                    depth=depth + 1,
                    max_depth=max_depth,
                    repositories=repositories,
                )
        except OSError:
            continue
