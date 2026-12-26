from __future__ import annotations

import os
import sys
from pathlib import Path

from repomaid import APP_ID


def is_macos(platform: str | None = None) -> bool:
    return (platform or sys.platform) == "darwin"


def default_config_path(platform: str | None = None) -> Path:
    if is_macos(platform):
        return Path.home() / "Library" / "Application Support" / APP_ID / "config.json"
    base = os.environ.get("XDG_CONFIG_HOME")
    config_home = Path(base) if base else Path.home() / ".config"
    return config_home / APP_ID / "config.json"


def default_cache_path(config_path: Path, *, platform: str | None = None) -> Path:
    config_path = Path(config_path)
    if is_macos(platform) and config_path == default_config_path(platform):
        return Path.home() / "Library" / "Caches" / APP_ID / "cache.json"
    return config_path.parent / "cache.json"
