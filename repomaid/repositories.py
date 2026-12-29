from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from os import scandir
from pathlib import Path

from repomaid.git import GitStatus, get_repository_status


@dataclass(frozen=True, slots=True)
class Repository:
    path: Path
    modified_at: datetime
    size: int = 0
    deps_size: int = 0
    uncommitted: bool = False
    unpushed: bool = False
    language: str = ""

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def protected(self) -> bool:
        return self.uncommitted or self.unpushed


DEPENDENCY_FOLDER_NAMES = frozenset(
    {
        "node_modules",
        "vendor",
        "bower_components",
        "jspm_packages",
        "third_party",
        "Pods",
        "Carthage",
        ".venv",
        "venv",
        ".tox",
        ".nox",
        ".dart_tool",
        ".pub-cache",
        ".pub",
    }
)


def windows_long_path(path: Path | str) -> str:
    """Return an extended-length path on Windows to bypass the 260-character limit."""
    raw = os.fspath(path)
    if os.name != "nt":
        return raw
    resolved = os.path.abspath(raw)
    if resolved.startswith(("\\\\?\\", "\\\\.\\")):
        return resolved
    if resolved.startswith("\\\\"):
        return f"\\\\?\\UNC\\{resolved[2:]}"
    return f"\\\\?\\{resolved}"


def _directory_size(directory: str) -> int:
    total = 0
    try:
        with scandir(directory) as entries:
            children = list(entries)
    except OSError:
        return 0

    for entry in children:
        try:
            if entry.is_dir(follow_symlinks=False):
                total += _directory_size(entry.path)
            elif entry.is_file(follow_symlinks=False):
                total += entry.stat(follow_symlinks=False).st_size
        except OSError:
            continue
    return total


def directory_size(directory: Path) -> int:
    """Return the total size in bytes of all regular files under *directory*."""
    return _directory_size(windows_long_path(directory))


def dependency_directories(repository: Path) -> list[Path]:
    """Return dependency folders directly under *repository*."""
    directories: list[Path] = []
    try:
        with scandir(repository) as entries:
            children = list(entries)
    except OSError:
        return directories

    for entry in children:
        if entry.name not in DEPENDENCY_FOLDER_NAMES:
            continue
        try:
            if entry.is_dir(follow_symlinks=False):
                directories.append(Path(entry.path))
        except OSError:
            continue
    directories.sort(key=lambda directory: directory.name.casefold())
    return directories


def dependencies_size(repository: Path) -> int:
    """Return the combined size of dependency folders directly under *repository*."""
    total = 0
    for directory in dependency_directories(repository):
        total += directory_size(directory)
    return total


def format_size(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    value = float(size)
    for unit in ("KB", "MB", "GB", "TB"):
        value /= 1024
        if value < 1024 or unit == "TB":
            return f"{value:.1f} {unit}"
    return f"{size} B"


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
    repository = _repository_at(directory)
    if repository is not None:
        repositories.append(repository)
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


@dataclass(frozen=True, slots=True)
class RepositoryFolder:
    path: Path
    children: tuple[Repository | RepositoryFolder, ...] = ()

    @property
    def name(self) -> str:
        return self.path.name or str(self.path)


RepositoryNode = Repository | RepositoryFolder


def scan_folder_tree(
    root: Path, *, max_depth: int = 2, include_size: bool = True
) -> RepositoryNode:
    """Scan *root* and build a tree of repositories and the folders containing them."""
    root = root.expanduser().resolve()
    if not root.is_dir():
        raise NotADirectoryError(f"Not a directory: {root}")

    node = _scan_tree(root, depth=0, max_depth=max_depth, include_size=include_size, is_root=True)
    assert node is not None
    return node


def _repository_at(directory: Path, *, include_size: bool = True) -> Repository | None:
    try:
        modified_at = (directory / ".git").stat().st_mtime
    except OSError:
        return None
    timestamp = datetime.fromtimestamp(modified_at).astimezone()
    if include_size:
        from repomaid.languages import detect_main_language

        size = directory_size(directory)
        deps_size = dependencies_size(directory)
        status = get_repository_status(directory)
        language = detect_main_language(directory)
    else:
        size = 0
        deps_size = 0
        status = GitStatus()
        language = ""
    return Repository(
        directory,
        timestamp,
        size,
        deps_size,
        status.uncommitted,
        status.unpushed,
        language,
    )


def _scan_tree(
    directory: Path,
    *,
    depth: int,
    max_depth: int,
    include_size: bool = True,
    is_root: bool = False,
) -> RepositoryNode | None:
    repository = _repository_at(directory, include_size=include_size)
    if repository is not None:
        return repository

    if depth >= max_depth:
        return None

    try:
        with scandir(directory) as entries:
            children = sorted(entries, key=lambda entry: entry.name.casefold())
    except OSError:
        return None if not is_root else RepositoryFolder(directory)

    nodes: list[RepositoryNode] = []
    for entry in children:
        if entry.name.startswith("."):
            continue
        try:
            if entry.is_dir(follow_symlinks=False):
                child = _scan_tree(
                    Path(entry.path),
                    depth=depth + 1,
                    max_depth=max_depth,
                    include_size=include_size,
                )
                if child is not None:
                    nodes.append(child)
        except OSError:
            continue

    if not nodes and not is_root:
        return None
    nodes.sort(key=lambda node: node.name.casefold())
    return RepositoryFolder(directory, tuple(nodes))


def count_repositories(nodes: list[RepositoryNode] | tuple[RepositoryNode, ...]) -> int:
    count = 0
    for node in nodes:
        if isinstance(node, RepositoryFolder):
            count += count_repositories(node.children)
        else:
            count += 1
    return count
