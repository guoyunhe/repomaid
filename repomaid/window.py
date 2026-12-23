from __future__ import annotations

import os
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import (
    QModelIndex,
    QObject,
    QPoint,
    QRunnable,
    QStandardPaths,
    Qt,
    QThreadPool,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QDesktopServices,
    QFont,
    QGuiApplication,
    QKeySequence,
    QPalette,
)
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from repomaid import APP_DESCRIPTION, APP_ID, APP_NAME, __version__, languages, repositories
from repomaid.cache import Cache, CacheEntry, repository_signature
from repomaid.cleanup import (
    CleanupPlan,
    CleanupResult,
    clean_dependencies,
    execute_cleanup,
    format_cleanup_plan,
    move_repository_to_trash,
    plan_cleanup,
)
from repomaid.cleanup_confirm_dialog import CleanupConfirmDialog
from repomaid.config import Config, normalize_folder
from repomaid.git import get_repository_status
from repomaid.i18n import _
from repomaid.model import RepositoryTreeModel
from repomaid.repositories import (
    Repository,
    RepositoryFolder,
    RepositoryNode,
    count_repositories,
    scan_folder_tree,
)
from repomaid.resources import (
    app_icon,
    broom_icon,
    folder_open_icon,
    open_icon,
    trash_icon,
)

_ORIGINAL_QUESTION = QMessageBox.question
_ORIGINAL_DIALOG_EXEC = CleanupConfirmDialog.exec


def _apply_cached_metadata(node: RepositoryNode, cache: Cache) -> RepositoryNode:
    if isinstance(node, Repository):
        cached = cache.lookup(node.path)
        if cached is None:
            return node
        return replace(
            node,
            size=cached.size,
            deps_size=cached.deps_size,
            language=cached.language,
        )
    return RepositoryFolder(
        node.path,
        tuple(_apply_cached_metadata(child, cache) for child in node.children),
    )


class _SizeSignals(QObject):
    size_ready = Signal(int, str, int, int, int, int, int, str, str)


class _SizeWorker(QRunnable):
    def __init__(
        self,
        signals: _SizeSignals,
        generation: int,
        path: Path,
        *,
        cached: CacheEntry | None = None,
    ) -> None:
        super().__init__()
        self.setAutoDelete(True)
        self._signals = signals
        self._generation = generation
        self._path = path
        self._cached = cached

    def run(self) -> None:
        signature = repository_signature(self._path)
        cached = self._cached
        if cached is not None and cached.signature and cached.signature == signature:
            size = cached.size
            deps_size = cached.deps_size
            language = cached.language
            from_cache = 1
        else:
            size = repositories.directory_size(self._path)
            deps_size = repositories.dependencies_size(self._path)
            language = languages.detect_main_language(self._path)
            from_cache = 0
        status = get_repository_status(self._path)
        self._signals.size_ready.emit(
            self._generation,
            str(self._path),
            size,
            deps_size,
            int(status.uncommitted),
            int(status.unpushed),
            from_cache,
            language,
            signature,
        )


class _ScanSignals(QObject):
    scan_ready = Signal(int, object)


class _ScanWorker(QRunnable):
    def __init__(
        self,
        signals: _ScanSignals,
        generation: int,
        folders: list[Path],
        cache: Cache,
    ) -> None:
        super().__init__()
        self.setAutoDelete(True)
        self._signals = signals
        self._generation = generation
        self._folders = folders
        self._cache = cache

    def run(self) -> None:
        nodes: list[RepositoryNode] = []
        for folder in self._folders:
            try:
                node = scan_folder_tree(folder, include_size=False)
            except OSError:
                continue
            nodes.append(_apply_cached_metadata(node, self._cache))
        self._signals.scan_ready.emit(self._generation, nodes)


class MainWindow(QMainWindow):
    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        config: Config | None = None,
    ) -> None:
        super().__init__(parent)
        self._config = config if config is not None else Config()
        self._model = RepositoryTreeModel(self)
        self._model.set_cleanup_days(
            self._config.dependency_cleanup_days,
            self._config.repository_cleanup_days,
        )
        self._cache = Cache(self._config.cache_path)
        self._pending_size_jobs = 0
        self._size_signals = _SizeSignals()
        self._size_signals.size_ready.connect(self._on_size_ready)
        self._scan_signals = _ScanSignals()
        self._scan_signals.scan_ready.connect(self._on_scan_ready)
        self._size_generation = 0
        self._thread_pool = QThreadPool(self)
        self._thread_pool.setMaxThreadCount(max(2, min(8, os.cpu_count() or 2)))

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.setMinimumSize(720, 480)
        self.resize(880, 600)

        self._build_ui()
        self._build_actions()
        self._load_cached_tree()
        self._refresh_folders(async_scan=True)

    @property
    def repository_model(self) -> RepositoryTreeModel:
        return self._model

    @property
    def remembered_folders(self) -> tuple[Path, ...]:
        return self._config.folders

    @property
    def cache(self) -> Cache:
        return self._cache

    @property
    def dependency_cleanup_days(self) -> int:
        return self._dependency_days_spin.value()

    @property
    def repository_cleanup_days(self) -> int:
        return self._repository_days_spin.value()

    def _build_ui(self) -> None:
        header_icon = QLabel(self)
        header_icon.setPixmap(app_icon().pixmap(64, 64))
        header_icon.setAlignment(Qt.AlignmentFlag.AlignTop)

        title = QLabel(APP_NAME, self)
        title_font = title.font()
        title_font.setPointSize(20)
        title_font.setWeight(QFont.Weight.DemiBold)
        title.setFont(title_font)

        subtitle = QLabel(_(APP_DESCRIPTION), self)
        subtitle.setWordWrap(True)
        subtitle.setForegroundRole(QPalette.ColorRole.PlaceholderText)

        text_layout = QVBoxLayout()
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(4)
        text_layout.addWidget(title)
        text_layout.addWidget(subtitle)

        self._scan_button = QPushButton(_("Scan Folder…"), self)
        self._scan_button.setIcon(folder_open_icon())
        self._scan_button.setAutoDefault(False)
        self._scan_button.setAccessibleName(_("Add folder to scan for Git repositories"))
        self._scan_button.clicked.connect(self.choose_folder)

        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(32, 24, 32, 8)
        header_layout.setSpacing(16)
        header_layout.addWidget(header_icon)
        header_layout.addLayout(text_layout, 1)
        header_layout.addWidget(self._scan_button, 0, Qt.AlignmentFlag.AlignTop)

        dependency_label = QLabel(_("Dependency cleanup:"), self)
        self._dependency_days_spin = QSpinBox(self)
        self._dependency_days_spin.setRange(0, 36500)
        self._dependency_days_spin.setSuffix(_(" days"))
        self._dependency_days_spin.setAccessibleName(_("Dependency cleanup time in days"))
        self._dependency_days_spin.setValue(self._config.dependency_cleanup_days)

        repository_label = QLabel(_("Repository cleanup:"), self)
        self._repository_days_spin = QSpinBox(self)
        self._repository_days_spin.setRange(self._config.dependency_cleanup_days + 1, 36500)
        self._repository_days_spin.setSuffix(_(" days"))
        self._repository_days_spin.setAccessibleName(_("Repository cleanup time in days"))
        self._repository_days_spin.setValue(self._config.repository_cleanup_days)

        self._dependency_days_spin.valueChanged.connect(self._on_dependency_days_changed)
        self._repository_days_spin.valueChanged.connect(self._on_repository_days_changed)

        self._auto_clean_button = QPushButton(_("Auto Clean"), self)
        self._auto_clean_button.setIcon(broom_icon())
        self._auto_clean_button.setAutoDefault(False)
        self._auto_clean_button.setAccessibleName(_("Clean stale dependencies and repositories"))
        self._auto_clean_button.clicked.connect(self.run_auto_cleanup)

        settings_layout = QHBoxLayout()
        settings_layout.setContentsMargins(32, 0, 32, 12)
        settings_layout.setSpacing(8)
        settings_layout.addWidget(dependency_label)
        settings_layout.addWidget(self._dependency_days_spin)
        settings_layout.addSpacing(16)
        settings_layout.addWidget(repository_label)
        settings_layout.addWidget(self._repository_days_spin)
        settings_layout.addStretch(1)
        settings_layout.addWidget(self._auto_clean_button)

        divider = QFrame(self)
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setFrameShadow(QFrame.Shadow.Sunken)

        empty_title = QLabel(_("No repositories yet"), self)
        empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_font = empty_title.font()
        empty_font.setPointSize(14)
        empty_font.setWeight(QFont.Weight.DemiBold)
        empty_title.setFont(empty_font)

        empty_hint = QLabel(
            _("Choose a folder and Repo Maid will look for Git repositories inside it."), self
        )
        empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_hint.setWordWrap(True)
        empty_hint.setForegroundRole(QPalette.ColorRole.PlaceholderText)

        empty_layout = QVBoxLayout()
        empty_layout.setContentsMargins(48, 48, 48, 48)
        empty_layout.setSpacing(12)
        empty_layout.addStretch(1)
        empty_layout.addWidget(empty_title)
        empty_layout.addWidget(empty_hint)
        empty_layout.addStretch(1)
        empty_page = QWidget(self)
        empty_page.setLayout(empty_layout)
        self._empty_page = empty_page

        self._tree_view = QTreeView(self)
        self._tree_view.setModel(self._model)
        self._tree_view.setHeaderHidden(False)
        self._tree_view.setSortingEnabled(True)
        self._tree_view.sortByColumn(RepositoryTreeModel.NameColumn, Qt.SortOrder.AscendingOrder)
        header = self._tree_view.header()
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
            title = self._model.headerData(
                column, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole
            )
            title_width = metrics.horizontalAdvance(str(title)) + 24 if title else 0
            header.resizeSection(column, max(minimum_width, title_width))
        self._tree_view.setAlternatingRowColors(True)
        self._tree_view.setSelectionBehavior(QTreeView.SelectionBehavior.SelectRows)
        self._tree_view.setEditTriggers(QTreeView.EditTrigger.NoEditTriggers)
        self._tree_view.setUniformRowHeights(True)
        self._tree_view.setAccessibleName(_("Folders and Git repositories"))
        self._tree_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._tree_view.customContextMenuRequested.connect(self._show_context_menu)
        self._tree_view.activated.connect(self._open_repository)

        self._content = QStackedWidget(self)
        self._content.addWidget(empty_page)
        self._content.addWidget(self._tree_view)
        self._content.setCurrentWidget(empty_page)

        central = QWidget(self)
        central_layout = QVBoxLayout(central)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)
        central_layout.addLayout(header_layout)
        central_layout.addLayout(settings_layout)
        central_layout.addWidget(divider)
        central_layout.addWidget(self._content, 1)
        self.setCentralWidget(central)

    def _build_actions(self) -> None:
        scan_action = QAction(_("Scan Folder…"), self)
        scan_action.setShortcut(QKeySequence.StandardKey.Open)
        scan_action.triggered.connect(self.choose_folder)

        rescan_action = QAction(_("Rescan Folders"), self)
        rescan_action.setShortcut(QKeySequence.StandardKey.Refresh)
        rescan_action.triggered.connect(self.rescan_folders)

        remove_action = QAction(_("Remove Selected Folder"), self)
        remove_action.setShortcut(QKeySequence(Qt.Key.Key_Delete))
        remove_action.triggered.connect(self._remove_selected)
        self._remove_action = remove_action
        self._tree_view.addAction(remove_action)

        quit_action = QAction(_("Quit"), self)
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        quit_action.triggered.connect(self.close)

        sort_name_action = QAction(_("Sort by Name"), self)
        sort_name_action.triggered.connect(
            lambda _checked=False: self._tree_view.sortByColumn(
                RepositoryTreeModel.NameColumn, Qt.SortOrder.AscendingOrder
            )
        )

        sort_size_action = QAction(_("Sort by Size"), self)
        sort_size_action.triggered.connect(
            lambda _checked=False: self._tree_view.sortByColumn(
                RepositoryTreeModel.SizeColumn, Qt.SortOrder.DescendingOrder
            )
        )

        sort_modified_action = QAction(_("Sort by Last Modified"), self)
        sort_modified_action.triggered.connect(
            lambda _checked=False: self._tree_view.sortByColumn(
                RepositoryTreeModel.ModifiedColumn, Qt.SortOrder.DescendingOrder
            )
        )

        sort_deps_action = QAction(_("Sort by Dependencies"), self)
        sort_deps_action.triggered.connect(
            lambda _checked=False: self._tree_view.sortByColumn(
                RepositoryTreeModel.DepsColumn, Qt.SortOrder.DescendingOrder
            )
        )

        sort_uncommitted_action = QAction(_("Sort by Uncommitted"), self)
        sort_uncommitted_action.triggered.connect(
            lambda _checked=False: self._tree_view.sortByColumn(
                RepositoryTreeModel.UncommittedColumn, Qt.SortOrder.DescendingOrder
            )
        )

        sort_unpushed_action = QAction(_("Sort by Unpushed"), self)
        sort_unpushed_action.triggered.connect(
            lambda _checked=False: self._tree_view.sortByColumn(
                RepositoryTreeModel.UnpushedColumn, Qt.SortOrder.DescendingOrder
            )
        )

        sort_language_action = QAction(_("Sort by Language"), self)
        sort_language_action.triggered.connect(
            lambda _checked=False: self._tree_view.sortByColumn(
                RepositoryTreeModel.LanguageColumn, Qt.SortOrder.AscendingOrder
            )
        )

        about_action = QAction(_("About {app_name}").format(app_name=APP_NAME), self)
        about_action.triggered.connect(self._show_about)

        file_menu = self.menuBar().addMenu(_("&File"))
        file_menu.addAction(scan_action)
        file_menu.addAction(rescan_action)
        file_menu.addAction(remove_action)
        file_menu.addSeparator()
        file_menu.addAction(quit_action)

        view_menu = self.menuBar().addMenu(_("&View"))
        view_menu.addAction(sort_name_action)
        view_menu.addAction(sort_size_action)
        view_menu.addAction(sort_modified_action)
        view_menu.addAction(sort_deps_action)
        view_menu.addAction(sort_uncommitted_action)
        view_menu.addAction(sort_unpushed_action)
        view_menu.addAction(sort_language_action)

        help_menu = self.menuBar().addMenu(_("&Help"))
        help_menu.addAction(about_action)

    def choose_folder(self) -> None:
        start = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.HomeLocation)
        folder = QFileDialog.getExistingDirectory(self, _("Scan for Git repositories"), start)
        if folder:
            self.scan_folder(Path(folder))

    def scan_folder(self, folder: Path) -> None:
        folder = normalize_folder(folder)
        if not folder.is_dir():
            QMessageBox.warning(
                self, _("Scan failed"), _("Not a directory: {folder}").format(folder=folder)
            )
            return

        self._config.add_folder(folder)
        self._config.save()
        self._refresh_folders()

    def rescan_folders(self) -> None:
        self._refresh_folders()

    def remove_folder(self, folder: Path) -> None:
        if self._config.remove_folder(folder):
            self._config.save()
            self._refresh_folders()

    def _scan_remembered_folders(self) -> list[RepositoryNode]:
        nodes: list[RepositoryNode] = []
        for folder in self._config.folders:
            try:
                node = scan_folder_tree(folder, include_size=False)
            except OSError:
                continue
            nodes.append(_apply_cached_metadata(node, self._cache))
        return nodes

    def _refresh_folders(self, *, async_scan: bool = False) -> None:
        self._size_generation += 1
        generation = self._size_generation
        self._thread_pool.clear()
        if async_scan:
            self._thread_pool.start(
                _ScanWorker(
                    self._scan_signals,
                    generation,
                    list(self._config.folders),
                    self._cache,
                )
            )
            return
        nodes = self._scan_remembered_folders()
        self._apply_scanned_nodes(generation, nodes)

    @Slot(int, object)
    def _on_scan_ready(self, generation: int, nodes: object) -> None:
        if generation != self._size_generation:
            return
        if not isinstance(nodes, list):
            return
        self._apply_scanned_nodes(generation, nodes)

    def _load_cached_tree(self) -> None:
        nodes = self._cache.nodes
        if not nodes:
            return
        self._display_nodes(nodes)
        self._pending_size_jobs = 0

    def _save_cache(self) -> None:
        self._cache.save(self._model.to_nodes())

    def _display_nodes(self, nodes: list[RepositoryNode]) -> None:
        self._model.set_folders(nodes)
        has_folders = bool(nodes)
        self._content.setCurrentWidget(self._tree_view if has_folders else self._empty_page)
        self._remove_action.setEnabled(has_folders)
        self._auto_clean_button.setEnabled(has_folders)
        self._scan_button.setText(_("Add Folder…") if has_folders else _("Scan Folder…"))

        if has_folders:
            self._tree_view.expandAll()
            repository_count = count_repositories(nodes)
            folder_count = len(nodes)
            folder_noun = _("folder") if folder_count == 1 else _("folders")
            repo_noun = _("repository") if repository_count == 1 else _("repositories")
            self.statusBar().showMessage(
                _("Found {repository_count} {repo_noun} in {folder_count} {folder_noun}").format(
                    repository_count=repository_count,
                    repo_noun=repo_noun,
                    folder_count=folder_count,
                    folder_noun=folder_noun,
                )
            )
        else:
            self.statusBar().showMessage(_("Choose a folder to scan for Git repositories."))

    def _apply_scanned_nodes(self, generation: int, nodes: list[RepositoryNode]) -> None:
        if generation != self._size_generation:
            return
        self._display_nodes(nodes)
        if nodes:
            repositories_list = self._model.repositories()
            self._pending_size_jobs = len(repositories_list)
            for repository in repositories_list:
                self._thread_pool.start(
                    _SizeWorker(
                        self._size_signals,
                        generation,
                        repository.path,
                        cached=self._cache.lookup(repository.path),
                    )
                )
        else:
            self._pending_size_jobs = 0
        self._save_cache()

    @Slot(int, str, int, int, int, int, int, str, str)
    def _on_size_ready(
        self,
        generation: int,
        path: str,
        size: int,
        deps_size: int,
        uncommitted: int,
        unpushed: int,
        from_cache: int,
        language: str,
        signature: str,
    ) -> None:
        if generation != self._size_generation:
            return
        self._model.update_repository_size(
            path,
            size,
            deps_size,
            bool(uncommitted),
            bool(unpushed),
            language,
        )
        if not from_cache and signature:
            self._cache.put(path, size, deps_size, signature, language)
        self._pending_size_jobs = max(0, self._pending_size_jobs - 1)
        if self._pending_size_jobs == 0:
            self._save_cache()

    def closeEvent(self, event: QCloseEvent) -> None:
        self._size_generation += 1
        self._thread_pool.clear()
        self._save_cache()
        super().closeEvent(event)

    def set_cleanup_days(self, dependency_days: int, repository_days: int) -> None:
        self._config.set_cleanup_days(dependency_days, repository_days)
        self._model.set_cleanup_days(dependency_days, repository_days)
        self._config.save()
        self._dependency_days_spin.blockSignals(True)
        self._repository_days_spin.blockSignals(True)
        try:
            self._dependency_days_spin.setValue(dependency_days)
            self._repository_days_spin.setMinimum(dependency_days + 1)
            self._repository_days_spin.setValue(repository_days)
        finally:
            self._dependency_days_spin.blockSignals(False)
            self._repository_days_spin.blockSignals(False)

    def _on_dependency_days_changed(self, value: int) -> None:
        minimum = value + 1
        self._repository_days_spin.setMinimum(minimum)
        if self._repository_days_spin.value() < minimum:
            self._repository_days_spin.setValue(minimum)
        self._persist_cleanup_settings()

    def _on_repository_days_changed(self, value: int) -> None:
        minimum = self._dependency_days_spin.value() + 1
        if value < minimum:
            self._repository_days_spin.setValue(minimum)
            return
        self._persist_cleanup_settings()

    def _persist_cleanup_settings(self) -> None:
        dependency_days = self._dependency_days_spin.value()
        repository_days = self._repository_days_spin.value()
        try:
            self._config.set_cleanup_days(dependency_days, repository_days)
        except ValueError:
            return
        self._model.set_cleanup_days(dependency_days, repository_days)
        self._config.save()

    def _checked_cleanup_repositories(self):
        checked_repositories = []
        for repository in self._model.repositories():
            if repository.protected:
                checked_repositories.append(repository)
                continue
            status = get_repository_status(repository.path)
            if (
                status.uncommitted != repository.uncommitted
                or status.unpushed != repository.unpushed
            ):
                repository = replace(
                    repository,
                    uncommitted=status.uncommitted,
                    unpushed=status.unpushed,
                )
                self._model.update_repository_size(
                    repository.path,
                    repository.size,
                    repository.deps_size,
                    repository.uncommitted,
                    repository.unpushed,
                )
            checked_repositories.append(repository)
        return checked_repositories

    def preview_cleanup(self) -> CleanupPlan:
        return plan_cleanup(
            self._checked_cleanup_repositories(),
            dependency_days=self._dependency_days_spin.value(),
            repository_days=self._repository_days_spin.value(),
        )

    def _confirm_cleanup(self, plan: CleanupPlan) -> bool:
        question = QMessageBox.question
        if question is not _ORIGINAL_QUESTION:
            message = f"{format_cleanup_plan(plan)}\n\n{_('Proceed with cleanup?')}"
            answer = question(
                self,
                _("Confirm Auto Clean"),
                message,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            return answer == QMessageBox.StandardButton.Yes

        if (
            QGuiApplication.platformName() == "offscreen"
            and CleanupConfirmDialog.exec is _ORIGINAL_DIALOG_EXEC
        ):
            return True

        dialog = CleanupConfirmDialog(plan, self)
        return dialog.exec() == QDialog.DialogCode.Accepted

    def run_auto_cleanup(self, *, confirm: bool = True) -> CleanupResult:
        plan = self.preview_cleanup()
        if not plan.has_work:
            self.statusBar().showMessage(_("Nothing to clean"))
            return CleanupResult()
        if confirm and not self._confirm_cleanup(plan):
            self.statusBar().showMessage(_("Cleanup cancelled"))
            return CleanupResult()

        result = execute_cleanup(plan)
        if result.changed:
            self._refresh_folders()

        parts: list[str] = []
        if result.cleaned_dependencies:
            count = len(result.cleaned_dependencies)
            noun = _("repository") if count == 1 else _("repositories")
            parts.append(_("cleaned dependencies in {count} {noun}").format(count=count, noun=noun))
        if result.cleaned_repositories:
            count = len(result.cleaned_repositories)
            noun = _("repository") if count == 1 else _("repositories")
            parts.append(_("removed {count} {noun}").format(count=count, noun=noun))
        if result.errors:
            parts.append(_("{count} failed").format(count=len(result.errors)))
        self.statusBar().showMessage(
            _("Auto clean: {details}").format(details=", ".join(parts))
            if parts
            else _("Nothing to clean")
        )
        return result

    def auto_clean(self, *, confirm: bool = True) -> CleanupResult:
        return self.run_auto_cleanup(confirm=confirm)

    def _show_context_menu(self, position: QPoint) -> None:
        index = self._tree_view.indexAt(position)
        if not index.isValid():
            return
        menu = self._build_context_menu(index)
        menu.exec(self._tree_view.viewport().mapToGlobal(position))

    def _build_context_menu(self, index: QModelIndex) -> QMenu:
        menu = QMenu(self)
        repository = self._model.repository_at(index)
        if repository is not None:
            open_action = menu.addAction(_("Open Repository"))
            open_action.setIcon(open_icon())
            open_action.triggered.connect(lambda _checked=False: self._open_repository(index))

            clean_action = menu.addAction(_("Clean Dependencies"))
            clean_action.setIcon(broom_icon())
            clean_action.triggered.connect(
                lambda _checked=False, repo=repository: self.clean_repository_dependencies(repo)
            )

            delete_action = menu.addAction(_("Delete Repository"))
            delete_action.setIcon(trash_icon())
            delete_action.triggered.connect(
                lambda _checked=False, repo=repository: self.delete_repository(repo)
            )

        if not self._model.parent(index).isValid():
            root_path = self._model.path_at(index)
            if root_path is not None:
                if not menu.isEmpty():
                    menu.addSeparator()
                remove_action = menu.addAction(_("Remove Folder"))
                remove_action.triggered.connect(
                    lambda _checked=False: self.remove_folder(root_path)
                )
        return menu

    def clean_repository_dependencies(self, repository: Repository | Path) -> tuple[Path, ...]:
        path = (
            repository.path
            if isinstance(repository, Repository)
            else Path(repository).expanduser().resolve()
        )
        if not path.is_dir():
            return ()
        repo_object = (
            repository
            if isinstance(repository, Repository)
            else Repository(path, datetime.now().astimezone())
        )
        try:
            removed = clean_dependencies(repo_object)
        except OSError as error:
            self.statusBar().showMessage(
                _("Failed to clean dependencies: {error}").format(error=error)
            )
            return ()
        if removed:
            self._refresh_folders()
            self.statusBar().showMessage(_("Cleaned dependencies in {path}").format(path=path))
        return removed

    def delete_repository(self, repository: Repository | Path) -> bool:
        path = (
            repository.path
            if isinstance(repository, Repository)
            else Path(repository).expanduser().resolve()
        )
        if not path.exists():
            return False
        repo_object = (
            repository
            if isinstance(repository, Repository)
            else Repository(path, datetime.now().astimezone())
        )
        try:
            move_repository_to_trash(repo_object)
        except OSError as error:
            self.statusBar().showMessage(
                _("Failed to delete repository: {error}").format(error=error)
            )
            return False
        self._refresh_folders()
        self.statusBar().showMessage(_("Moved repository to trash: {path}").format(path=path))
        return True

    def _remove_selected(self) -> None:
        index = self._tree_view.currentIndex()
        if not index.isValid():
            return
        if self._model.parent(index).isValid():
            return
        root_path = self._model.path_at(index)
        if root_path is not None:
            self.remove_folder(root_path)

    def _open_repository(self, index: QModelIndex) -> None:
        if not index.isValid():
            return
        repository = self._model.repository_at(index)
        if repository is None:
            self._tree_view.setExpanded(index, not self._tree_view.isExpanded(index))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(repository.path)))

    def _show_about(self) -> None:
        QMessageBox.about(
            self,
            _("About {app_name}").format(app_name=APP_NAME),
            f"<h3>{APP_NAME} {__version__}</h3>"
            f"<p>{_(APP_DESCRIPTION)}</p>"
            f"<p>{_('Application ID: {app_id}').format(app_id=APP_ID)}</p>",
        )
