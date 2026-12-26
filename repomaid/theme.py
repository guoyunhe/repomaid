"""Theme-aware colors and Breeze icon theme integration for macOS/Windows."""

from __future__ import annotations

import configparser
import os
import sys
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPalette
from PySide6.QtWidgets import QApplication, QProxyStyle, QStyle

BREEZE_DIR = Path(__file__).resolve().parent / "_breeze"


def is_breeze_platform(platform: str | None = None) -> bool:
    return (platform or sys.platform) in ("win32", "darwin")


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
    if not sys.platform.startswith("linux"):
        return None, None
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


def _is_dark_palette(app: QGuiApplication | None = None) -> bool:
    instance = app if app is not None else QGuiApplication.instance()
    if instance is None:
        return False
    palette = instance.palette()
    return palette.color(QPalette.ColorRole.Window).lightness() < 128


def is_dark_mode(app: QGuiApplication | None = None) -> bool:
    instance = app if app is not None else QGuiApplication.instance()
    if instance is not None:
        style_hints = instance.styleHints()
        if style_hints is not None:
            scheme = style_hints.colorScheme()
            if scheme == Qt.ColorScheme.Dark:
                return True
            if scheme == Qt.ColorScheme.Light:
                return False
    return _is_dark_palette(instance)


def warning_color() -> QColor:
    warning, _error = _kde_theme_colors()
    if warning is not None:
        return warning
    return QColor("#e5a50a" if is_dark_mode() else "#b45309")


def error_color() -> QColor:
    _warning, error = _kde_theme_colors()
    if error is not None:
        return error
    return QColor("#ff7b72" if is_dark_mode() else "#c01c28")


class _CompactMenuBarStyle(QProxyStyle):
    """Trim the oversized default menu bar item height of Qt's windows11 style."""

    def sizeFromContents(self, contents_type, option, size, widget=None) -> QSize:
        result = super().sizeFromContents(contents_type, option, size, widget)
        if contents_type == QStyle.ContentsType.CT_MenuBarItem:
            return QSize(
                min(result.width(), size.width() + 14),
                min(result.height(), size.height() + 8),
            )
        return result


def apply_platform_theme(app: QApplication, *, platform: str | None = None) -> bool:
    """Configure Breeze icon theme on macOS/Windows while keeping native Qt style."""
    active_platform = platform or sys.platform
    if not is_breeze_platform(active_platform):
        return False

    if active_platform == "win32":
        style = app.style()
        if (
            style is not None
            and not isinstance(style, _CompactMenuBarStyle)
            and style.objectName().lower() == "windows11"
        ):
            app.setStyle(_CompactMenuBarStyle(style.objectName()))

    dark = is_dark_mode(app)

    icons_dir = BREEZE_DIR / "icons"
    if icons_dir.is_dir():
        icons_dir_str = str(icons_dir)
        search_paths = QIcon.themeSearchPaths()
        if icons_dir_str not in search_paths:
            QIcon.setThemeSearchPaths([icons_dir_str, *search_paths])
        QIcon.setThemeName("breeze-dark" if dark else "breeze")
    return True
