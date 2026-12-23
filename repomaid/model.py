from __future__ import annotations

from typing import Any

from PySide6.QtCore import QAbstractListModel, QModelIndex, QObject, Qt

from repomaid.repositories import Repository


class RepositoryListModel(QAbstractListModel):
    RepositoryRole = Qt.ItemDataRole.UserRole + 1

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._repositories: list[Repository] = []

    def rowCount(self, parent: QModelIndex | None = None) -> int:
        if parent is not None and parent.isValid():
            return 0
        return len(self._repositories)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or not 0 <= index.row() < len(self._repositories):
            return None

        repository = self._repositories[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return repository.name
        if role == Qt.ItemDataRole.ToolTipRole:
            return str(repository.path)
        if role == self.RepositoryRole:
            return repository
        return None

    def set_repositories(self, repositories: list[Repository]) -> None:
        self.beginResetModel()
        self._repositories = list(repositories)
        self.endResetModel()

    def repository_at(self, row: int) -> Repository:
        return self._repositories[row]
