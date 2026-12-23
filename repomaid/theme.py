"""Theme-aware warning and error colors for Linux desktops."""

from __future__ import annotations

import configparser
import os
from pathlib import Path

from PySide6.QtGui import QColor, QGuiApplication, QPalette


def _parse_color(value: str) -> QColor | None:
    value = value.strip()
    if not value:
        return None
    if value.startswith("#"):
        color = QColor(value)
        return color if color.isValid() else None
    parts = [part.strip() for part in value.split(",")]
    if len(parts) == 3:
        try:
            red, green, blue = (int(part) for part in parts)
        except ValueError:
            return None
        color = QColor(red, green, blue)
        return color if color.isValid() else None
    return None


def _kde_theme_colors() -> tuple[QColor | None, QColor | None]:
    config_home = os.environ.get("XDG_CONFIG_HOME")
    base = Path(config_home) if config_home else Path.home() / ".config"
    config_path = base / "kdeglobals"
    if not config_path.is_file():
        return None, None

    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read(config_path, encoding="utf-8")
    except (OSError, configparser.Error):
        return None, None

    for section in ("Colors:View", "Colors:Window"):
        if not parser.has_section(section):
            continue
        warning = _parse_color(parser.get(section, "ForegroundNeutral", fallback=""))
        error = _parse_color(parser.get(section, "ForegroundNegative", fallback=""))
        if warning is not None and error is not None:
            return warning, error
    return None, None


def _is_dark_palette() -> bool:
    app = QGuiApplication.instance()
    if app is None:
        return False
    palette = app.palette()
    return palette.color(QPalette.ColorRole.Window).lightness() < 128


def warning_color() -> QColor:
    warning, _error = _kde_theme_colors()
    if warning is not None:
        return warning
    return QColor("#e5a50a" if _is_dark_palette() else "#b45309")


def error_color() -> QColor:
    _warning, error = _kde_theme_colors()
    if error is not None:
        return error
    return QColor("#ff7b72" if _is_dark_palette() else "#c01c28")
