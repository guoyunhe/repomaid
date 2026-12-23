from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QWidget,
)

from repomaid.i18n import _
from repomaid.resources import broom_icon


class CleanupSettingsBar(QWidget):
    """Cleanup time settings and the auto cleanup button."""

    auto_clean_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        dependency_label = QLabel(_("Dependency cleanup:"), self)
        self.dependency_spin = QSpinBox(self)
        self.dependency_spin.setRange(0, 36500)
        self.dependency_spin.setSuffix(_(" days"))
        self.dependency_spin.setAccessibleName(_("Dependency cleanup time in days"))

        repository_label = QLabel(_("Repository cleanup:"), self)
        self.repository_spin = QSpinBox(self)
        self.repository_spin.setRange(0, 36500)
        self.repository_spin.setSuffix(_(" days"))
        self.repository_spin.setAccessibleName(_("Repository cleanup time in days"))

        self.auto_clean_button = QPushButton(_("Auto Clean"), self)
        self.auto_clean_button.setIcon(broom_icon())
        self.auto_clean_button.setAutoDefault(False)
        self.auto_clean_button.setAccessibleName(_("Clean stale dependencies and repositories"))
        self.auto_clean_button.clicked.connect(
            lambda _checked=False: self.auto_clean_requested.emit()
        )

        self.progress_bar = QProgressBar(self)
        self.progress_bar.setObjectName("cleanupProgressBar")
        self.progress_bar.setFixedWidth(160)
        self.progress_bar.setRange(0, 1)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(False)
        self.progress_bar.setAccessibleName(_("Cleanup progress"))

        layout = QHBoxLayout(self)
        layout.setContentsMargins(32, 0, 32, 12)
        layout.setSpacing(8)
        layout.addWidget(dependency_label)
        layout.addWidget(self.dependency_spin)
        layout.addSpacing(16)
        layout.addWidget(repository_label)
        layout.addWidget(self.repository_spin)
        layout.addStretch(1)
        layout.addWidget(self.progress_bar)
        layout.addWidget(self.auto_clean_button)

    @property
    def dependency_days(self) -> int:
        return self.dependency_spin.value()

    @property
    def repository_days(self) -> int:
        return self.repository_spin.value()

    def set_values(self, dependency_days: int, repository_days: int) -> None:
        self.dependency_spin.blockSignals(True)
        self.repository_spin.blockSignals(True)
        try:
            self.dependency_spin.setValue(dependency_days)
            self.repository_spin.setMinimum(dependency_days + 1)
            self.repository_spin.setValue(repository_days)
        finally:
            self.dependency_spin.blockSignals(False)
            self.repository_spin.blockSignals(False)
