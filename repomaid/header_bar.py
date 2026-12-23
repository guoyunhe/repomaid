from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QPalette
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from repomaid import APP_NAME
from repomaid.i18n import _
from repomaid.resources import app_icon, folder_open_icon


class HeaderBar(QWidget):
    """Header with application branding and the folder scan button."""

    scan_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        header_icon = QLabel(self)
        header_icon.setPixmap(app_icon().pixmap(64, 64))
        header_icon.setAlignment(Qt.AlignmentFlag.AlignTop)

        title = QLabel(APP_NAME, self)
        title_font = title.font()
        title_font.setPointSize(20)
        title_font.setWeight(QFont.Weight.DemiBold)
        title.setFont(title_font)

        subtitle = QLabel(
            _("Keep local Git repositories spotless by sweeping away stale projects."), self
        )
        subtitle.setWordWrap(True)
        subtitle.setForegroundRole(QPalette.ColorRole.PlaceholderText)

        text_layout = QVBoxLayout()
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(4)
        text_layout.addWidget(title)
        text_layout.addWidget(subtitle)

        self.scan_button = QPushButton(_("Scan Folder…"), self)
        self.scan_button.setIcon(folder_open_icon())
        self.scan_button.setAutoDefault(False)
        self.scan_button.setAccessibleName(_("Add folder to scan for Git repositories"))
        self.scan_button.clicked.connect(lambda _checked=False: self.scan_requested.emit())

        layout = QHBoxLayout(self)
        layout.setContentsMargins(32, 24, 32, 8)
        layout.setSpacing(16)
        layout.addWidget(header_icon)
        layout.addLayout(text_layout, 1)
        layout.addWidget(self.scan_button, 0, Qt.AlignmentFlag.AlignTop)
