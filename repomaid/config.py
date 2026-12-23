from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

from repomaid import APP_ID

logger = logging.getLogger(__name__)

DEFAULT_DEPENDENCY_CLEANUP_DAYS = 30
DEFAULT_REPOSITORY_CLEANUP_DAYS = 90


def default_config_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME")
    config_home = Path(base) if base else Path.home() / ".config"
    return config_home / APP_ID / "config.json"


def normalize_folder(folder: Path | str) -> Path:
    return Path(folder).expanduser().resolve()


def _coerce_days(value: object, default: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        return default
    if value < 0:
        return default
    return value


@dataclass
class Config:
    path: Path = field(default_factory=default_config_path)
    _folders: list[Path] = field(default_factory=list, init=False, repr=False)
    _dependency_cleanup_days: int = field(
        default=DEFAULT_DEPENDENCY_CLEANUP_DAYS, init=False, repr=False
    )
    _repository_cleanup_days: int = field(
        default=DEFAULT_REPOSITORY_CLEANUP_DAYS, init=False, repr=False
    )

    def __post_init__(self) -> None:
        self.path = Path(self.path)
        self.load()

    @property
    def folders(self) -> tuple[Path, ...]:
        return tuple(self._folders)

    @property
    def cache_path(self) -> Path:
        return self.path.with_name(f"{self.path.stem}.sizes.json")

    @property
    def size_cache_path(self) -> Path:
        return self.cache_path

    @property
    def dependency_cleanup_days(self) -> int:
        return self._dependency_cleanup_days

    @property
    def repository_cleanup_days(self) -> int:
        return self._repository_cleanup_days

    def add_folder(self, folder: Path | str) -> bool:
        normalized = normalize_folder(folder)
        if normalized in self._folders:
            return False
        self._folders.append(normalized)
        return True

    def remove_folder(self, folder: Path | str) -> bool:
        normalized = normalize_folder(folder)
        try:
            self._folders.remove(normalized)
        except ValueError:
            return False
        return True

    def set_cleanup_days(self, dependency_days: int, repository_days: int) -> None:
        if isinstance(dependency_days, bool) or isinstance(repository_days, bool):
            raise ValueError("Cleanup days must be integers")
        if not isinstance(dependency_days, int) or not isinstance(repository_days, int):
            raise ValueError("Cleanup days must be integers")
        if dependency_days < 0:
            raise ValueError("Dependency cleanup days cannot be negative")
        if repository_days <= dependency_days:
            raise ValueError("Repository cleanup days must be longer than dependency cleanup days")
        self._dependency_cleanup_days = dependency_days
        self._repository_cleanup_days = repository_days

    def load(self) -> None:
        self._folders = []
        self._dependency_cleanup_days = DEFAULT_DEPENDENCY_CLEANUP_DAYS
        self._repository_cleanup_days = DEFAULT_REPOSITORY_CLEANUP_DAYS
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError, TypeError) as error:
            logger.warning("Failed to read config %s: %s", self.path, error)
            return

        if not isinstance(data, dict):
            return

        dependency_days = _coerce_days(
            data.get("dependency_cleanup_days"), DEFAULT_DEPENDENCY_CLEANUP_DAYS
        )
        repository_days = _coerce_days(
            data.get("repository_cleanup_days"), DEFAULT_REPOSITORY_CLEANUP_DAYS
        )
        if repository_days <= dependency_days:
            repository_days = dependency_days + 1
        self._dependency_cleanup_days = dependency_days
        self._repository_cleanup_days = repository_days

        raw_folders = data.get("folders", [])
        if not isinstance(raw_folders, list):
            return
        for raw_folder in raw_folders:
            if not isinstance(raw_folder, str):
                continue
            try:
                normalized = normalize_folder(raw_folder)
            except OSError:
                continue
            if normalized not in self._folders:
                self._folders.append(normalized)

    def save(self) -> bool:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "version": 1,
                "folders": [str(folder) for folder in self._folders],
                "dependency_cleanup_days": self._dependency_cleanup_days,
                "repository_cleanup_days": self._repository_cleanup_days,
            }
            temporary_path = self.path.with_name(f"{self.path.name}.tmp")
            temporary_path.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
            temporary_path.replace(self.path)
        except OSError as error:
            logger.warning("Failed to write config %s: %s", self.path, error)
            return False
        return True
