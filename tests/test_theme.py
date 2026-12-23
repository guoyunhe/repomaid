from pathlib import Path

from PySide6.QtGui import QColor

from repomaid.theme import error_color, warning_color


def test_theme_colors_prefer_kde_color_scheme(tmp_path: Path, monkeypatch) -> None:
    config_home = tmp_path / "config"
    config_home.mkdir()
    (config_home / "kdeglobals").write_text(
        "[Colors:View]\nForegroundNeutral=241,170,12\nForegroundNegative=218,68,83\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config_home))

    assert warning_color() == QColor(241, 170, 12)
    assert error_color() == QColor(218, 68, 83)
