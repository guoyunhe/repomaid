from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHeaderView, QTreeView, QWidget

from repomaid.i18n import _
from repomaid.model import RepositoryTreeModel


class RepositoryTreeView(QTreeView):
    """Tree view configured for repository columns and summary data."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setHeaderHidden(False)
        self.setSortingEnabled(True)
        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QTreeView.SelectionBehavior.SelectRows)
        self.setEditTriggers(QTreeView.EditTrigger.NoEditTriggers)
        self.setUniformRowHeights(True)
        self.setAccessibleName(_("Folders and Git repositories"))
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

    def set_repository_model(self, model: RepositoryTreeModel) -> None:
        self.setModel(model)
        self.sortByColumn(RepositoryTreeModel.NameColumn, Qt.SortOrder.AscendingOrder)
        self._configure_columns(model)

    def _configure_columns(self, model: RepositoryTreeModel) -> None:
        header = self.header()
        header.setSectionResizeMode(RepositoryTreeModel.NameColumn, QHeaderView.ResizeMode.Stretch)
        header.setStretchLastSection(False)
        metrics = header.fontMetrics()
        minimum_widths = {
            RepositoryTreeModel.SizeColumn: 80,
            RepositoryTreeModel.DepsColumn: 80,
            RepositoryTreeModel.ModifiedColumn: 140,
            RepositoryTreeModel.UncommittedColumn: 100,
            RepositoryTreeModel.UnpushedColumn: 100,
            RepositoryTreeModel.LanguageColumn: 100,
        }
        for column, minimum_width in minimum_widths.items():
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
            title = model.headerData(column, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole)
            title_width = metrics.horizontalAdvance(str(title)) + 24 if title else 0
            header.resizeSection(column, max(minimum_width, title_width))
