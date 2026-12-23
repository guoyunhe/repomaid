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


@dataclass(frozen=True, slots=True)
class RepositoryFolder:
    path: Path
    children: tuple[Repository | RepositoryFolder, ...] = ()

    @property
    def name(self) -> str:
        return self.path.name or str(self.path)


RepositoryNode = Repository | RepositoryFolder


def scan_folder_tree(root: Path, *, max_depth: int = 2) -> RepositoryNode:
    """Scan *root* and build a tree of repositories and the folders containing them."""
    root = root.expanduser().resolve()
    if not root.is_dir():
        raise NotADirectoryError(f"Not a directory: {root}")

    node = _scan_tree(root, depth=0, max_depth=max_depth, is_root=True)
    assert node is not None
    return node


def _repository_at(directory: Path) -> Repository | None:
    try:
        modified_at = (directory / ".git").stat().st_mtime
    except OSError:
        return None
    timestamp = datetime.fromtimestamp(modified_at).astimezone()
    return Repository(directory, timestamp)


def _scan_tree(
    directory: Path, *, depth: int, max_depth: int, is_root: bool = False
) -> RepositoryNode | None:
    repository = _repository_at(directory)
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
                child = _scan_tree(Path(entry.path), depth=depth + 1, max_depth=max_depth)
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
