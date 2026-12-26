import sys
from pathlib import Path

import pytest
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import QApplication, QMainWindow, QStyleFactory

from repomaid import theme as theme_module
from repomaid.theme import (
    _CompactMenuBarStyle,
    apply_platform_theme,
    error_color,
    is_breeze_platform,
    warning_color,
)


def test_theme_colors_prefer_kde_color_scheme(tmp_path: Path, monkeypatch) -> None:
    config_home = tmp_path / "config"
    config_home.mkdir()
    (config_home / "kdeglobals").write_text(
        "[Colors:View]\nForegroundNeutral=241,170,12\nForegroundNegative=218,68,83\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config_home))
    monkeypatch.setattr(sys, "platform", "linux")

    assert warning_color() == QColor(241, 170, 12)
    assert error_color() == QColor(218, 68, 83)


def test_theme_colors_ignore_kde_config_on_macos(tmp_path: Path, monkeypatch) -> None:
    config_home = tmp_path / "config"
    config_home.mkdir()
    (config_home / "kdeglobals").write_text(
        "[Colors:View]\nForegroundNeutral=241,170,12\nForegroundNegative=218,68,83\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config_home))
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(theme_module, "is_dark_mode", lambda _app=None: False)

    assert warning_color() == QColor("#b45309")
    assert error_color() == QColor("#c01c28")


def test_is_breeze_platform() -> None:
    assert is_breeze_platform("win32") is True
    assert is_breeze_platform("darwin") is True
    assert is_breeze_platform("linux") is False


def test_apply_platform_theme_noop_on_linux(qapp: QApplication) -> None:
    previous_style = qapp.style().objectName()
    previous_sheet = qapp.styleSheet()
    previous_theme = QIcon.themeName()

    assert apply_platform_theme(qapp, platform="linux") is False
    assert qapp.style().objectName() == previous_style
    assert qapp.styleSheet() == previous_sheet
    assert QIcon.themeName() == previous_theme


def test_apply_platform_theme_on_windows_sets_breeze_icons_and_keeps_native_style(
    qapp: QApplication, tmp_path: Path, monkeypatch
) -> None:
    import repomaid.theme as theme_module

    fake_breeze_dir = tmp_path / "_breeze"
    (fake_breeze_dir / "icons" / "breeze" / "scalable" / "actions").mkdir(parents=True)
    monkeypatch.setattr(theme_module, "BREEZE_DIR", fake_breeze_dir)
    monkeypatch.setattr(theme_module, "is_dark_mode", lambda _app=None: False)

    applied_styles: list[object] = []
    original_set_style = qapp.setStyle

    def spy_set_style(style):
        applied_styles.append(style)
        return original_set_style(style)

    monkeypatch.setattr(qapp, "setStyle", spy_set_style)

    previous_style = qapp.style().objectName()
    previous_sheet = qapp.styleSheet()
    previous_theme = QIcon.themeName()
    previous_paths = QIcon.themeSearchPaths()
    try:
        assert apply_platform_theme(qapp, platform="win32") is True
        assert all(
            not isinstance(style, str) or style.lower() != "fusion" for style in applied_styles
        )
        assert QIcon.themeName() == "breeze"
        assert str(fake_breeze_dir / "icons") in QIcon.themeSearchPaths()
        assert qapp.styleSheet() == previous_sheet
    finally:
        qapp.setStyle(previous_style)
        qapp.setStyleSheet(previous_sheet)
        QIcon.setThemeName(previous_theme)
        QIcon.setThemeSearchPaths(previous_paths)


def test_compact_menubar_style_reduces_windows11_height(qapp: QApplication) -> None:
    available_styles = set(QStyleFactory.keys())
    if "windows11" not in available_styles:
        pytest.skip("windows11 style not available")

    previous_style = qapp.style().objectName()
    try:
        qapp.setStyle("windows11")
        raw_window = QMainWindow()
        raw_window.menuBar().addMenu("File")
        raw_window.menuBar().addMenu("View")
        raw_height = raw_window.menuBar().sizeHint().height()

        qapp.setStyle(_CompactMenuBarStyle("windows11"))
        compact_window = QMainWindow()
        compact_window.menuBar().addMenu("File")
        compact_window.menuBar().addMenu("View")
        compact_height = compact_window.menuBar().sizeHint().height()

        assert compact_height < raw_height
        assert compact_height <= 26
    finally:
        qapp.setStyle(previous_style)
