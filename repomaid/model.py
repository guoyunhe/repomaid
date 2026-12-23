from __future__ import annotations

from collections import Counter
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import QAbstractItemModel, QAbstractListModel, QModelIndex, QObject, Qt
from PySide6.QtGui import QColor

from repomaid.cleanup import CleanupStatus, classify_modified_at
from repomaid.config import (
    DEFAULT_DEPENDENCY_CLEANUP_DAYS,
    DEFAULT_REPOSITORY_CLEANUP_DAYS,
)
from repomaid.i18n import _
from repomaid.repositories import (
    Repository,
    RepositoryFolder,
    RepositoryNode,
    format_size,
)
from repomaid.theme import error_color, warning_color


def _dominant_language(children: list[_TreeNode]) -> str:
    languages = [child.language for child in children if child.language]
    if not languages:
        return ""
    counts = Counter(languages)
    return min(
        counts,
        key=lambda language: (-counts[language], language.casefold(), language),
    )


def format_modified_at(modified_at: datetime | None) -> str:
    if modified_at is None:
        return ""
    return modified_at.strftime("%Y-%m-%d %H:%M")


class _TreeNode:
    __slots__ = (
        "children",
        "deps_size",
        "language",
        "modified_at",
        "name",
        "parent",
        "path",
        "repository",
        "row",
        "size",
        "uncommitted",
        "unpushed",
    )

    def __init__(
        self,
        path: Path,
        name: str,
        repository: Repository | None,
        parent: _TreeNode | None,
        size: int = 0,
        modified_at: datetime | None = None,
        deps_size: int = 0,
        uncommitted: bool = False,
        unpushed: bool = False,
        language: str = "",
    ) -> None:
        self.path = path
        self.name = name
        self.repository = repository
        self.parent = parent
        self.children: list[_TreeNode] = []
        self.row = 0
        self.size = size
        self.modified_at = modified_at
        self.deps_size = deps_size
        self.uncommitted = uncommitted
        self.unpushed = unpushed
        self.language = language

    @property
    def is_folder(self) -> bool:
        return self.repository is None


def _build_node(node: RepositoryNode, parent: _TreeNode | None = None) -> _TreeNode:
    if isinstance(node, Repository):
        return _TreeNode(
            node.path,
            node.name,
            node,
            parent,
            node.size,
            node.modified_at,
            node.deps_size,
            node.uncommitted,
            node.unpushed,
            node.language,
        )

    tree_node = _TreeNode(node.path, node.name, None, parent)
    tree_node.children = [_build_node(child, tree_node) for child in node.children]
    for row, child in enumerate(tree_node.children):
        child.row = row
    tree_node.size = sum(child.size for child in tree_node.children)
    tree_node.deps_size = sum(child.deps_size for child in tree_node.children)
    modified_dates = [
        child.modified_at for child in tree_node.children if child.modified_at is not None
    ]
    tree_node.modified_at = max(modified_dates) if modified_dates else None
    tree_node.uncommitted = any(child.uncommitted for child in tree_node.children)
    tree_node.unpushed = any(child.unpushed for child in tree_node.children)
    tree_node.language = _dominant_language(tree_node.children)
    return tree_node


class RepositoryTreeModel(QAbstractItemModel):
    NameColumn = 0
    SizeColumn = 1
    DepsColumn = 2
    ModifiedColumn = 3
    UncommittedColumn = 4
    UnpushedColumn = 5
    LanguageColumn = 6
    Columns = (
        NameColumn,
        SizeColumn,
        DepsColumn,
        ModifiedColumn,
        UncommittedColumn,
        UnpushedColumn,
        LanguageColumn,
    )

    RepositoryRole = Qt.ItemDataRole.UserRole + 1
    PathRole = Qt.ItemDataRole.UserRole + 2
    IsRepositoryRole = Qt.ItemDataRole.UserRole + 3
    SizeRole = Qt.ItemDataRole.UserRole + 4
    ModifiedRole = Qt.ItemDataRole.UserRole + 5
    DepsSizeRole = Qt.ItemDataRole.UserRole + 6
    CleanupStatusRole = Qt.ItemDataRole.UserRole + 7
    UncommittedRole = Qt.ItemDataRole.UserRole + 8
    UnpushedRole = Qt.ItemDataRole.UserRole + 9
    LanguageRole = Qt.ItemDataRole.UserRole + 10

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._roots: list[_TreeNode] = []
        self._repository_nodes: dict[Path, _TreeNode] = {}
        self._sort_column = self.NameColumn
        self._sort_order = Qt.SortOrder.AscendingOrder
        self._dependency_cleanup_days = DEFAULT_DEPENDENCY_CLEANUP_DAYS
        self._repository_cleanup_days = DEFAULT_REPOSITORY_CLEANUP_DAYS
        self._warning_color: QColor = warning_color()
        self._error_color: QColor = error_color()

    @property
    def sort_column(self) -> int:
        return self._sort_column

    @property
    def sort_order(self) -> Qt.SortOrder:
        return self._sort_order

    @property
    def dependency_cleanup_days(self) -> int:
        return self._dependency_cleanup_days

    @property
    def repository_cleanup_days(self) -> int:
        return self._repository_cleanup_days

    @property
    def warning_color(self) -> QColor:
        return self._warning_color

    @property
    def error_color(self) -> QColor:
        return self._error_color

    def set_cleanup_days(self, dependency_days: int, repository_days: int) -> None:
        if dependency_days < 0:
            raise ValueError("Dependency cleanup days cannot be negative")
        if repository_days <= dependency_days:
            raise ValueError("Repository cleanup days must be longer than dependency cleanup days")
        if (
            dependency_days == self._dependency_cleanup_days
            and repository_days == self._repository_cleanup_days
        ):
            return
        self._dependency_cleanup_days = dependency_days
        self._repository_cleanup_days = repository_days
        self._emit_modified_column_changed()

    def cleanup_status(self, modified_at: datetime | None) -> CleanupStatus | None:
        if modified_at is None:
            return None
        return classify_modified_at(
            modified_at,
            dependency_days=self._dependency_cleanup_days,
            repository_days=self._repository_cleanup_days,
        )

    def columnCount(self, parent: QModelIndex | None = None) -> int:
        return len(self.Columns)

    def rowCount(self, parent: QModelIndex | None = None) -> int:
        if parent is None or not parent.isValid():
            return len(self._roots)
        node = parent.internalPointer()
        if not isinstance(node, _TreeNode):
            return 0
        return len(node.children)

    def index(self, row: int, column: int, parent: QModelIndex | None = None) -> QModelIndex:
        if column not in self.Columns or row < 0:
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
        return self.createIndex(node.row, self.NameColumn, node.parent)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        node = index.internalPointer()
        if not isinstance(node, _TreeNode):
            return None

        if role == Qt.ItemDataRole.DisplayRole:
            if index.column() == self.SizeColumn:
                return format_size(node.size)
            if index.column() == self.ModifiedColumn:
                return format_modified_at(node.modified_at)
            if index.column() == self.DepsColumn:
                return format_size(node.deps_size)
            if index.column() == self.UncommittedColumn:
                return _("Yes") if node.uncommitted else ""
            if index.column() == self.UnpushedColumn:
                return _("Yes") if node.unpushed else ""
            if index.column() == self.LanguageColumn:
                return node.language
            return node.name
        if role == Qt.ItemDataRole.ToolTipRole:
            if index.column() == self.SizeColumn:
                return _("{size} bytes").format(size=f"{node.size:,}")
            if index.column() == self.DepsColumn:
                return _("{size} bytes").format(size=f"{node.deps_size:,}")
            if index.column() == self.UncommittedColumn:
                return _("Has uncommitted changes") if node.uncommitted else ""
            if index.column() == self.UnpushedColumn:
                return _("Has local commits not pushed to remote") if node.unpushed else ""
            if index.column() == self.LanguageColumn:
                return node.language
            if index.column() == self.ModifiedColumn:
                if node.modified_at is None:
                    return ""
                return node.modified_at.isoformat(sep=" ", timespec="seconds")
            return str(node.path)
        if role == Qt.ItemDataRole.TextAlignmentRole and index.column() in (
            self.SizeColumn,
            self.DepsColumn,
        ):
            return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        if role == Qt.ItemDataRole.ForegroundRole and index.column() == self.ModifiedColumn:
            status = self.cleanup_status(node.modified_at)
            if status is CleanupStatus.ERROR:
                return self._error_color
            if status is CleanupStatus.WARNING:
                return self._warning_color
            return None
        if role == self.RepositoryRole:
            return node.repository
        if role == self.PathRole:
            return node.path
        if role == self.IsRepositoryRole:
            return node.repository is not None
        if role == self.SizeRole:
            return node.size
        if role == self.ModifiedRole:
            return node.modified_at
        if role == self.DepsSizeRole:
            return node.deps_size
        if role == self.CleanupStatusRole:
            status = self.cleanup_status(node.modified_at)
            return status.value if status is not None else None
        if role == self.UncommittedRole:
            return node.uncommitted
        if role == self.UnpushedRole:
            return node.unpushed
        if role == self.LanguageRole:
            return node.language
        return None

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if orientation != Qt.Orientation.Horizontal:
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            if section == self.NameColumn:
                return _("Name")
            if section == self.SizeColumn:
                return _("Size")
            if section == self.ModifiedColumn:
                return _("Last Modified")
            if section == self.DepsColumn:
                return _("Deps")
            if section == self.UncommittedColumn:
                return _("Uncommitted")
            if section == self.UnpushedColumn:
                return _("Unpushed")
            if section == self.LanguageColumn:
                return _("Language")
        if role == Qt.ItemDataRole.TextAlignmentRole and section in (
            self.SizeColumn,
            self.DepsColumn,
        ):
            return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        return None

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        flags = super().flags(index)
        if index.isValid():
            return flags | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled
        return flags

    def set_folders(self, folders: list[RepositoryNode]) -> None:
        self.beginResetModel()
        self._roots = [_build_node(folder) for folder in folders]
        self._repository_nodes = {}

        def register(node: _TreeNode) -> None:
            if node.repository is not None:
                self._repository_nodes[node.path] = node
            for child in node.children:
                register(child)

        for root in self._roots:
            register(root)
        self._apply_sort()
        self.endResetModel()

    def update_repository_size(
        self,
        path: Path | str,
        size: int,
        deps_size: int | None = None,
        uncommitted: bool | None = None,
        unpushed: bool | None = None,
        language: str | None = None,
    ) -> bool:
        repository_path = Path(path)
        node = self._repository_nodes.get(repository_path)
        if node is None:
            try:
                repository_path = repository_path.expanduser().resolve()
            except OSError:
                return False
            node = self._repository_nodes.get(repository_path)
        if node is None or node.repository is None:
            return False
        new_deps_size = node.deps_size if deps_size is None else deps_size
        new_uncommitted = node.uncommitted if uncommitted is None else uncommitted
        new_unpushed = node.unpushed if unpushed is None else unpushed
        new_language = node.language if language is None else language
        if (
            node.repository.size == size
            and node.repository.deps_size == new_deps_size
            and node.repository.uncommitted == new_uncommitted
            and node.repository.unpushed == new_unpushed
            and node.repository.language == new_language
        ):
            return True

        node.size = size
        node.deps_size = new_deps_size
        node.uncommitted = new_uncommitted
        node.unpushed = new_unpushed
        node.language = new_language
        node.repository = replace(
            node.repository,
            size=size,
            deps_size=new_deps_size,
            uncommitted=new_uncommitted,
            unpushed=new_unpushed,
            language=new_language,
        )
        affected = [node]
        parent = node.parent
        while parent is not None:
            parent.size = sum(child.size for child in parent.children)
            parent.deps_size = sum(child.deps_size for child in parent.children)
            parent.uncommitted = any(child.uncommitted for child in parent.children)
            parent.unpushed = any(child.unpushed for child in parent.children)
            parent.language = _dominant_language(parent.children)
            affected.append(parent)
            parent = parent.parent

        resorted = self._sort_column in (
            self.SizeColumn,
            self.DepsColumn,
            self.UncommittedColumn,
            self.UnpushedColumn,
            self.LanguageColumn,
        )
        if resorted:
            self._resort()

        for affected_node in affected:
            index = self._index_for_node(affected_node)
            if not index.isValid():
                continue
            parent_index = self.parent(index)
            self.dataChanged.emit(
                index,
                self.index(index.row(), self.Columns[-1], parent_index),
            )
        return True

    def _emit_modified_column_changed(self) -> None:
        def visit(node: _TreeNode) -> None:
            index = self._index_for_node(node)
            if index.isValid():
                parent_index = self.parent(index)
                column_index = self.index(node.row, self.ModifiedColumn, parent_index)
                self.dataChanged.emit(column_index, column_index)
            for child in node.children:
                visit(child)

        for root in self._roots:
            visit(root)

    def _index_for_node(self, node: _TreeNode) -> QModelIndex:
        if node.parent is None:
            return self.createIndex(node.row, self.NameColumn, node)
        parent_index = self._index_for_node(node.parent)
        if not parent_index.isValid():
            return QModelIndex()
        return self.createIndex(node.row, self.NameColumn, node)

    def sort(
        self,
        column: int,
        order: Qt.SortOrder = Qt.SortOrder.AscendingOrder,
    ) -> None:
        if column not in self.Columns:
            return
        self._sort_column = column
        self._sort_order = order
        if not self._roots:
            return
        self._resort()

    def _resort(self) -> None:
        persistent_indexes = self.persistentIndexList()
        persisted_nodes = [
            (index, index.internalPointer(), index.column()) for index in persistent_indexes
        ]
        self.layoutAboutToBeChanged.emit()
        self._apply_sort()
        new_indexes: list[QModelIndex] = []
        for _index, node, column in persisted_nodes:
            if isinstance(node, _TreeNode):
                new_indexes.append(self.createIndex(node.row, column, node))
            else:
                new_indexes.append(QModelIndex())
        self.changePersistentIndexList(persistent_indexes, new_indexes)
        self.layoutChanged.emit()

    def _apply_sort(self) -> None:
        reverse = self._sort_order == Qt.SortOrder.DescendingOrder
        column = self._sort_column

        def sort_nodes(nodes: list[_TreeNode]) -> None:
            if column == self.SizeColumn:
                nodes.sort(
                    key=lambda node: (node.size, node.name.casefold()),
                    reverse=reverse,
                )
            elif column == self.DepsColumn:
                nodes.sort(
                    key=lambda node: (node.deps_size, node.name.casefold()),
                    reverse=reverse,
                )
            elif column == self.ModifiedColumn:
                nodes.sort(
                    key=lambda node: (
                        node.modified_at.timestamp() if node.modified_at is not None else 0.0,
                        node.name.casefold(),
                    ),
                    reverse=reverse,
                )
            elif column == self.UncommittedColumn:
                nodes.sort(
                    key=lambda node: (node.uncommitted, node.name.casefold()),
                    reverse=reverse,
                )
            elif column == self.UnpushedColumn:
                nodes.sort(
                    key=lambda node: (node.unpushed, node.name.casefold()),
                    reverse=reverse,
                )
            elif column == self.LanguageColumn:
                nodes.sort(
                    key=lambda node: (node.language.casefold(), node.name.casefold()),
                    reverse=reverse,
                )
            else:
                nodes.sort(
                    key=lambda node: (node.name.casefold(), node.size),
                    reverse=reverse,
                )
            for row, node in enumerate(nodes):
                node.row = row
                sort_nodes(node.children)

        sort_nodes(self._roots)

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

    def to_nodes(self) -> list[RepositoryNode]:
        def convert(node: _TreeNode) -> RepositoryNode:
            if node.repository is not None:
                return node.repository
            return RepositoryFolder(
                node.path,
                tuple(convert(child) for child in node.children),
            )

        return [convert(root) for root in self._roots]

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
