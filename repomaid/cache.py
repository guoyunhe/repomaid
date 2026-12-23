from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class CachedSize:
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


def default_cache_path(config_path: Path) -> Path:
    config_path = Path(config_path)
    return config_path.with_name(f"{config_path.stem}.sizes.json")


class SizeCache:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._entries: dict[str, CachedSize] = {}
        self._dirty = False
        self.load()

    @property
    def dirty(self) -> bool:
        return self._dirty

    def __len__(self) -> int:
        return len(self._entries)

    def get(self, repository: Path | str) -> CachedSize | None:
        key = str(Path(repository).expanduser().resolve())
        entry = self._entries.get(key)
        if entry is None:
            return None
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
        entry = CachedSize(
            size=size,
            deps_size=deps_size,
            signature=signature,
            language=language,
        )
        if self._entries.get(key) == entry:
            return
        self._entries[key] = entry
        self._dirty = True

    def remove(self, repository: Path | str) -> None:
        key = str(Path(repository).expanduser().resolve())
        if self._entries.pop(key, None) is not None:
            self._dirty = True

    def prune(self, existing_repositories: set[Path | str]) -> None:
        keys = {str(Path(path).expanduser().resolve()) for path in existing_repositories}
        removed = [key for key in self._entries if key not in keys]
        for key in removed:
            del self._entries[key]
        if removed:
            self._dirty = True

    def load(self) -> None:
        self._entries = {}
        self._dirty = False
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError, TypeError) as error:
            logger.warning("Failed to read size cache %s: %s", self.path, error)
            return

        raw_repositories = data.get("repositories", {}) if isinstance(data, dict) else {}
        if not isinstance(raw_repositories, dict):
            return
        for raw_path, raw_entry in raw_repositories.items():
            if not isinstance(raw_path, str) or not isinstance(raw_entry, dict):
                continue
            size = raw_entry.get("size")
            deps_size = raw_entry.get("deps_size")
            signature = raw_entry.get("signature")
            language = raw_entry.get("language", "")
            if not isinstance(language, str):
                language = ""
            if (
                isinstance(size, bool)
                or isinstance(deps_size, bool)
                or not isinstance(size, int)
                or not isinstance(deps_size, int)
                or size < 0
                or deps_size < 0
                or not isinstance(signature, str)
            ):
                continue
            self._entries[raw_path] = CachedSize(size, deps_size, signature, language)

    def save(self) -> bool:
        if not self._dirty and self.path.exists():
            return True
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "version": 1,
                "repositories": {
                    path: {
                        "size": entry.size,
                        "deps_size": entry.deps_size,
                        "signature": entry.signature,
                        "language": entry.language,
                    }
                    for path, entry in self._entries.items()
                },
            }
            temporary_path = self.path.with_name(f"{self.path.name}.tmp")
            temporary_path.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
            temporary_path.replace(self.path)
        except OSError as error:
            logger.warning("Failed to write size cache %s: %s", self.path, error)
            return False
        self._dirty = False
        return True
