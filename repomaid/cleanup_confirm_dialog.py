from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from repomaid.cleanup import CleanupPlan, format_cleanup_plan
from repomaid.i18n import _
from repomaid.repositories import format_size


class CleanupConfirmDialog(QDialog):
    def __init__(self, plan: CleanupPlan, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(_("Confirm Auto Clean"))
        self.setModal(True)
        self.resize(640, 420)

        self.summary_label = QLabel(
            _("Estimated space to free: {size}").format(size=format_size(plan.freed_bytes)),
            self,
        )
        summary_font = self.summary_label.font()
        summary_font.setWeight(QFont.Weight.DemiBold)
        self.summary_label.setFont(summary_font)

        self.details_text = format_cleanup_plan(plan, include_estimate=False)
        self.details_label = QLabel(self.details_text, self)
        self.details_label.setWordWrap(True)
        self.details_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.details_label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.details_label.setContentsMargins(8, 8, 8, 8)

        self.scroll_area = QScrollArea(self)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll_area.setWidget(self.details_label)

        prompt = QLabel(_("Proceed with cleanup?"), self)

        cancel_button = QPushButton(_("Cancel"), self)
        cancel_button.setAutoDefault(True)
        cancel_button.setDefault(True)
        cancel_button.clicked.connect(self.reject)

        clean_button = QPushButton(_("Clean"), self)
        clean_button.setAutoDefault(False)
        clean_button.clicked.connect(self.accept)

        button_layout = QHBoxLayout()
        button_layout.addStretch(1)
        button_layout.addWidget(cancel_button)
        button_layout.addWidget(clean_button)

        layout = QVBoxLayout(self)
        layout.addWidget(self.summary_label)
        layout.addWidget(self.scroll_area, 1)
        layout.addWidget(prompt)
        layout.addLayout(button_layout)
