from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

import repomaid.resources as resources_module
from repomaid.resources import (
    app_icon,
    broom_icon,
    folder_open_icon,
    open_icon,
    trash_icon,
)


def test_app_icon_is_available_from_source_checkout(qapp: QApplication) -> None:
    assert not app_icon().isNull()


def test_linux_theme_icons_use_freedesktop_theme_names(qapp: QApplication, monkeypatch) -> None:
    requested: list[str] = []

    def fake_from_theme(name: str, *args) -> QIcon:
        requested.append(name)
        icon = QIcon()
        pixmap = qapp.style().standardIcon(qapp.style().StandardPixmap.SP_FileIcon).pixmap(16, 16)
        icon.addPixmap(pixmap)
        return icon

    monkeypatch.setattr(QIcon, "fromTheme", staticmethod(fake_from_theme))

    assert not broom_icon().isNull()
    assert requested[0] == "edit-clear-history"
    requested.clear()
    assert not folder_open_icon().isNull()
    assert requested[0] == "folder-open"
    requested.clear()
    assert not open_icon().isNull()
    assert requested[0] == "document-open"
    requested.clear()
    assert not trash_icon().isNull()
    assert requested[0] == "user-trash"


def test_breeze_svg_fallback_on_windows(qapp: QApplication, tmp_path: Path, monkeypatch) -> None:
    actions_dir = tmp_path / "_breeze" / "icons" / "breeze" / "scalable" / "actions"
    actions_dir.mkdir(parents=True)
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 22 22">'
        '<rect width="22" height="22" fill="#232629"/></svg>'
    )
    for name in ("edit-clear-history", "folder-open", "document-open", "user-trash"):
        (actions_dir / f"{name}.svg").write_text(svg, encoding="utf-8")

    monkeypatch.setattr(QIcon, "fromTheme", staticmethod(lambda _name, *_args: QIcon()))
    monkeypatch.setattr(resources_module, "BREEZE_DIR", tmp_path / "_breeze")
    monkeypatch.setattr(resources_module, "is_breeze_platform", lambda: True)
    monkeypatch.setattr(resources_module, "is_dark_mode", lambda: False)

    assert not broom_icon().isNull()
    assert not folder_open_icon().isNull()
    assert not open_icon().isNull()
    assert not trash_icon().isNull()
