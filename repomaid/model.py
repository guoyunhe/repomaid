from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QAbstractItemModel, QAbstractListModel, QModelIndex, QObject, Qt

from repomaid.repositories import Repository, RepositoryNode


class _TreeNode:
    __slots__ = ("children", "name", "parent", "path", "repository", "row")

    def __init__(
        self,
        path: Path,
        name: str,
        repository: Repository | None,
        parent: _TreeNode | None,
    ) -> None:
        self.path = path
        self.name = name
        self.repository = repository
        self.parent = parent
        self.children: list[_TreeNode] = []
        self.row = 0

    @property
    def is_folder(self) -> bool:
        return self.repository is None


def _build_node(node: RepositoryNode, parent: _TreeNode | None = None) -> _TreeNode:
    if isinstance(node, Repository):
        return _TreeNode(node.path, node.name, node, parent)

    tree_node = _TreeNode(node.path, node.name, None, parent)
    tree_node.children = [_build_node(child, tree_node) for child in node.children]
    for row, child in enumerate(tree_node.children):
        child.row = row
    return tree_node


class RepositoryTreeModel(QAbstractItemModel):
    RepositoryRole = Qt.ItemDataRole.UserRole + 1
    PathRole = Qt.ItemDataRole.UserRole + 2
    IsRepositoryRole = Qt.ItemDataRole.UserRole + 3

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._roots: list[_TreeNode] = []

    def columnCount(self, parent: QModelIndex | None = None) -> int:
        return 1

    def rowCount(self, parent: QModelIndex | None = None) -> int:
        if parent is None or not parent.isValid():
            return len(self._roots)
        node = parent.internalPointer()
        if parent.column() > 0 or not isinstance(node, _TreeNode):
            return 0
        return len(node.children)

    def index(self, row: int, column: int, parent: QModelIndex | None = None) -> QModelIndex:
        if column != 0 or row < 0:
            return QModelIndex()

        if parent is None or not parent.isValid():
            if row >= len(self._roots):
                return QModelIndex()
            return self.createIndex(row, column, self._roots[row])

        parent_node = parent.internalPointer()
        if not isinstance(parent_node, _TreeNode) or row >= len(parent_node.children):
            return QModelIndex()
        return self.createIndex(row, column, parent_node.children[row])

    def parent(self, index: QModelIndex) -> QModelIndex:  # type: ignore[override]
        if not index.isValid():
            return QModelIndex()
        node = index.internalPointer()
        if not isinstance(node, _TreeNode) or node.parent is None:
            return QModelIndex()
        return self.createIndex(node.row, 0, node.parent)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        node = index.internalPointer()
        if not isinstance(node, _TreeNode):
            return None

        if role == Qt.ItemDataRole.DisplayRole:
            return node.name
        if role == Qt.ItemDataRole.ToolTipRole:
            return str(node.path)
        if role == self.RepositoryRole:
            return node.repository
        if role == self.PathRole:
            return node.path
        if role == self.IsRepositoryRole:
            return node.repository is not None
        return None

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        flags = super().flags(index)
        if index.isValid():
            return flags | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled
        return flags | Qt.ItemFlag.ItemIsDropEnabled

    def set_folders(self, folders: list[RepositoryNode]) -> None:
        self.beginResetModel()
        self._roots = [_build_node(folder) for folder in folders]
        for row, node in enumerate(self._roots):
            node.row = row
        self.endResetModel()

    def repository_at(self, index: QModelIndex) -> Repository | None:
        if not index.isValid():
            return None
        node = index.internalPointer()
        if not isinstance(node, _TreeNode):
            return None
        return node.repository

    def path_at(self, index: QModelIndex) -> Path | None:
        if not index.isValid():
            return None
        node = index.internalPointer()
        if not isinstance(node, _TreeNode):
            return None
        return node.path

    def root_path_at(self, index: QModelIndex) -> Path | None:
        if not index.isValid():
            return None
        node = index.internalPointer()
        if not isinstance(node, _TreeNode):
            return None
        while node.parent is not None:
            node = node.parent
        return node.path

    def repositories(self) -> list[Repository]:
        result: list[Repository] = []

        def collect(node: _TreeNode) -> None:
            if node.repository is not None:
                result.append(node.repository)
                return
            for child in node.children:
                collect(child)

        for root in self._roots:
            collect(root)
        return result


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
