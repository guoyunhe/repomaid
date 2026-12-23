from __future__ import annotations

import sysconfig
from pathlib import Path

from PySide6.QtGui import QIcon

from repomaid import APP_ID

ICON_FILENAME = f"{APP_ID}.svg"


def _icon_fallback_paths() -> tuple[Path, ...]:
    return (
        Path(sysconfig.get_path("data")) / "share/icons/hicolor/scalable/apps" / ICON_FILENAME,
        Path(__file__).resolve().parents[1] / "data" / ICON_FILENAME,
    )


def app_icon() -> QIcon:
    icon = QIcon.fromTheme(APP_ID)
    if not icon.isNull():
        return icon

    for path in _icon_fallback_paths():
        if path.is_file():
            return QIcon(str(path))
    return QIcon()
