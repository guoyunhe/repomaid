from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QStandardPaths

from repomaid import APP_ID


def is_macos(platform: str | None = None) -> bool:
    return (platform or sys.platform) == "darwin"


def _standard_path(location: QStandardPaths.StandardLocation) -> Path | None:
    value = QStandardPaths.writableLocation(location)
    return Path(value) if value else None


def generic_config_dir() -> Path:
    """Return Qt's shared configuration directory (XDG config home on Linux)."""
    path = _standard_path(QStandardPaths.StandardLocation.GenericConfigLocation)
    return path if path is not None else Path.home() / ".config"


def _app_config_dir(platform: str | None = None) -> Path:
    # Qt maps config locations to ~/Library/Preferences on macOS, while Repo Maid
    # keeps its config in Application Support.
    location = (
        QStandardPaths.StandardLocation.GenericDataLocation
        if is_macos(platform)
        else QStandardPaths.StandardLocation.GenericConfigLocation
    )
    base = _standard_path(location)
    return (base if base is not None else Path.home()) / APP_ID


def _legacy_config_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME")
    config_home = Path(base) if base else Path.home() / ".config"
    return config_home / APP_ID / "config.json"


def default_config_path(platform: str | None = None) -> Path:
    config_path = _app_config_dir(platform) / "config.json"
    if config_path.exists():
        return config_path
    legacy_path = _legacy_config_path()
    if legacy_path != config_path and legacy_path.exists():
        return legacy_path
    return config_path


def default_cache_path(config_path: Path, *, platform: str | None = None) -> Path:
    config_path = Path(config_path)
    if config_path == default_config_path(platform):
        cache_root = _standard_path(QStandardPaths.StandardLocation.GenericCacheLocation)
        if cache_root is not None:
            return cache_root / APP_ID / "cache.json"
    return config_path.parent / "cache.json"
