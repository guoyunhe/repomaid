from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from repomaid import paths
from repomaid.repositories import Repository, RepositoryFolder, RepositoryNode

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class CacheEntry:
    size: int
    deps_size: int
    signature: str
    language: str = ""


def repository_signature(repository: Path) -> str:
    """Build a cheap signature from repository and top-level entry timestamps."""
    try:
        root_mtime_ns = repository.stat().st_mtime_ns
        git_mtime_ns = (repository / ".git").stat().st_mtime_ns
        entries: list[list[object]] = []
        with os.scandir(repository) as iterator:
            for entry in iterator:
                try:
                    stat = entry.stat(follow_symlinks=False)
                    is_directory = entry.is_dir(follow_symlinks=False)
                except OSError:
                    continue
                entries.append(
                    [
                        entry.name,
                        is_directory,
                        stat.st_mtime_ns,
                        stat.st_size if not is_directory else 0,
                    ]
                )
    except OSError:
        return ""

    entries.sort(key=lambda item: str(item[0]))
    payload = {
        "root_mtime_ns": root_mtime_ns,
        "git_mtime_ns": git_mtime_ns,
        "entries": entries,
    }
    return json.dumps(payload, separators=(",", ":"), sort_keys=True)


def default_cache_path(config_path: Path, *, platform: str | None = None) -> Path:
    """Return the shared cache file path for the given config path."""
    return paths.default_cache_path(config_path, platform=platform)


def _read_cache_file(path: Path) -> dict[str, object]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, TypeError) as error:
        logger.warning("Failed to read cache %s: %s", path, error)
        return {}
    return data if isinstance(data, dict) else {}


def _write_cache_file(path: Path, data: dict[str, object]) -> bool:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = path.with_name(f"{path.name}.tmp")
        temporary_path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        temporary_path.replace(path)
    except OSError as error:
        logger.warning("Failed to write cache %s: %s", path, error)
        return False
    return True


def _serialize_tree_node(node: RepositoryNode, entries: dict[str, CacheEntry]) -> dict[str, object]:
    if isinstance(node, Repository):
        entry = entries.get(str(node.path))
        return {
            "type": "repository",
            "path": str(node.path),
            "modified_at": node.modified_at.isoformat(),
            "size": node.size,
            "deps_size": node.deps_size,
            "uncommitted": node.uncommitted,
            "unpushed": node.unpushed,
            "language": node.language,
            "signature": entry.signature if entry is not None else "",
        }
    return {
        "type": "folder",
        "path": str(node.path),
        "children": [_serialize_tree_node(child, entries) for child in node.children],
    }


def _deserialize_tree_node(raw: object) -> RepositoryNode | None:
    if not isinstance(raw, dict):
        return None
    raw_path = raw.get("path")
    if not isinstance(raw_path, str) or not raw_path:
        return None
    path = Path(raw_path)
    node_type = raw.get("type")
    if node_type == "repository":
        raw_modified = raw.get("modified_at")
        if isinstance(raw_modified, str):
            try:
                modified_at = datetime.fromisoformat(raw_modified)
            except ValueError:
                modified_at = datetime.now().astimezone()
        else:
            modified_at = datetime.now().astimezone()
        if modified_at.tzinfo is None:
            modified_at = modified_at.astimezone()
        size = raw.get("size", 0)
        deps_size = raw.get("deps_size", 0)
        if (
            isinstance(size, bool)
            or isinstance(deps_size, bool)
            or not isinstance(size, int)
            or not isinstance(deps_size, int)
            or size < 0
            or deps_size < 0
        ):
            size = 0
            deps_size = 0
        uncommitted = raw.get("uncommitted", False)
        unpushed = raw.get("unpushed", False)
        language = raw.get("language", "")
        return Repository(
            path,
            modified_at,
            size,
            deps_size,
            uncommitted if isinstance(uncommitted, bool) else False,
            unpushed if isinstance(unpushed, bool) else False,
            language if isinstance(language, str) else "",
        )
    if node_type == "folder":
        raw_children = raw.get("children", [])
        children: list[RepositoryNode] = []
        if isinstance(raw_children, list):
            for raw_child in raw_children:
                child = _deserialize_tree_node(raw_child)
                if child is not None:
                    children.append(child)
        return RepositoryFolder(path, tuple(children))
    return None


def _entry_from_node(raw: object) -> tuple[str, CacheEntry] | None:
    if not isinstance(raw, dict) or raw.get("type") != "repository":
        return None
    path = raw.get("path")
    if not isinstance(path, str) or not path:
        return None
    size = raw.get("size", 0)
    deps_size = raw.get("deps_size", 0)
    signature = raw.get("signature", "")
    language = raw.get("language", "")
    if (
        isinstance(size, bool)
        or isinstance(deps_size, bool)
        or not isinstance(size, int)
        or not isinstance(deps_size, int)
        or size < 0
        or deps_size < 0
    ):
        size = 0
        deps_size = 0
    return path, CacheEntry(
        size,
        deps_size,
        signature if isinstance(signature, str) else "",
        language if isinstance(language, str) else "",
    )


def _collect_entries(raw_node: object, entries: dict[str, CacheEntry]) -> None:
    if not isinstance(raw_node, dict):
        return
    if raw_node.get("type") == "repository":
        pair = _entry_from_node(raw_node)
        if pair is not None:
            entries[pair[0]] = pair[1]
        return
    raw_children = raw_node.get("children", [])
    if isinstance(raw_children, list):
        for raw_child in raw_children:
            _collect_entries(raw_child, entries)


class Cache:
    """Single cache for the scanned tree and repository size/language metadata."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._nodes: list[RepositoryNode] = []
        self._entries: dict[str, CacheEntry] = {}
        self.load()

    def __len__(self) -> int:
        return len(self._entries)

    @property
    def nodes(self) -> list[RepositoryNode]:
        return list(self._nodes)

    def lookup(self, repository: Path | str) -> CacheEntry | None:
        """Return the cached metadata without validating its filesystem signature."""
        key = str(Path(repository))
        entry = self._entries.get(key)
        if entry is not None:
            return entry
        return self._entries.get(str(Path(repository).expanduser().resolve()))

    def get(self, repository: Path | str) -> CacheEntry | None:
        entry = self.lookup(repository)
        if entry is None:
            return None
        key = str(Path(repository).expanduser().resolve())
        if not entry.signature or repository_signature(Path(key)) != entry.signature:
            return None
        return entry

    def put(
        self,
        repository: Path | str,
        size: int,
        deps_size: int,
        signature: str | None = None,
        language: str = "",
    ) -> None:
        key = str(Path(repository).expanduser().resolve())
        if signature is None:
            signature = repository_signature(Path(key))
        self._entries[key] = CacheEntry(size, deps_size, signature, language)

    def remove(self, repository: Path | str) -> None:
        self._entries.pop(str(Path(repository).expanduser().resolve()), None)

    def load(self) -> None:
        self._nodes = []
        self._entries = {}
        data = _read_cache_file(self.path)
        raw_folders = data.get("folders")
        if not isinstance(raw_folders, list):
            return
        for raw_folder in raw_folders:
            node = _deserialize_tree_node(raw_folder)
            if node is not None:
                self._nodes.append(node)
            _collect_entries(raw_folder, self._entries)

    def save(self, nodes: list[RepositoryNode]) -> bool:
        entries: dict[str, CacheEntry] = {}

        def collect(node: RepositoryNode) -> None:
            if isinstance(node, Repository):
                key = str(node.path)
                existing = self._entries.get(key)
                entries[key] = CacheEntry(
                    node.size,
                    node.deps_size,
                    existing.signature if existing is not None else "",
                    node.language,
                )
                return
            for child in node.children:
                collect(child)

        for node in nodes:
            collect(node)

        self._entries = entries
        self._nodes = list(nodes)
        payload = {
            "version": 1,
            "folders": [_serialize_tree_node(node, entries) for node in self._nodes],
        }
        return _write_cache_file(self.path, payload)
