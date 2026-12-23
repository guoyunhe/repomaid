from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

from repomaid import APP_ID

logger = logging.getLogger(__name__)


def default_config_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME")
    config_home = Path(base) if base else Path.home() / ".config"
    return config_home / APP_ID / "config.json"


def normalize_folder(folder: Path | str) -> Path:
    return Path(folder).expanduser().resolve()


@dataclass
class Config:
    path: Path = field(default_factory=default_config_path)
    _folders: list[Path] = field(default_factory=list, init=False, repr=False)

    def __post_init__(self) -> None:
        self.path = Path(self.path)
        self.load()

    @property
    def folders(self) -> tuple[Path, ...]:
        return tuple(self._folders)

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

    def load(self) -> None:
        self._folders = []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError, TypeError) as error:
            logger.warning("Failed to read config %s: %s", self.path, error)
            return

        raw_folders = data.get("folders", []) if isinstance(data, dict) else []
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
            payload = {"version": 1, "folders": [str(folder) for folder in self._folders]}
            temporary_path = self.path.with_name(f"{self.path.name}.tmp")
            temporary_path.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
            temporary_path.replace(self.path)
        except OSError as error:
            logger.warning("Failed to write config %s: %s", self.path, error)
            return False
        return True
