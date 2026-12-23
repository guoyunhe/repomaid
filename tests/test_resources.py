from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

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
