from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import (
    QModelIndex,
    QStandardPaths,
    Qt,
    QThreadPool,
    QUrl,
    Slot,
)
from PySide6.QtGui import QAction, QCloseEvent, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from repomaid import APP_ID, APP_NAME, __version__
from repomaid.cache import Cache
from repomaid.cleanup_actions import CleanupActionsMixin, CleanupResultHandle
from repomaid.cleanup_settings_bar import CleanupSettingsBar
from repomaid.config import Config, normalize_folder
from repomaid.empty_state_widget import EmptyStateWidget
from repomaid.header_bar import HeaderBar
from repomaid.i18n import _
from repomaid.model import RepositoryTreeModel
from repomaid.repositories import RepositoryNode, count_repositories, scan_folder_tree
from repomaid.repository_tree_view import RepositoryTreeView
from repomaid.resources import app_icon
from repomaid.workers import (
    CleanupSignals,
    ScanSignals,
    ScanWorker,
    SizeSignals,
    SizeWorker,
    apply_cached_metadata,
)


class MainWindow(QMainWindow, CleanupActionsMixin):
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
        self._size_progress_total = 0
        self._size_signals = SizeSignals()
        self._size_signals.size_ready.connect(self._on_size_ready)
        self._scan_signals = ScanSignals()
        self._scan_signals.scan_progress.connect(self._on_scan_progress)
        self._scan_signals.scan_ready.connect(self._on_scan_ready)
        self._cleanup_signals = CleanupSignals()
        self._cleanup_signals.progress.connect(self._on_cleanup_progress)
        self._cleanup_signals.finished.connect(self._on_cleanup_finished)
        self._size_generation = 0
        self._cleanup_generation = 0
        self._cleanup_in_progress = False
        self._cleanup_handles: dict[int, CleanupResultHandle] = {}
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
        self._header_bar = HeaderBar(self)
        self._header_bar.scan_requested.connect(self.choose_folder)
        self._scan_button = self._header_bar.scan_button

        self._cleanup_bar = CleanupSettingsBar(self)
        self._cleanup_bar.dependency_spin.setValue(self._config.dependency_cleanup_days)
        self._cleanup_bar.repository_spin.setMinimum(self._config.dependency_cleanup_days + 1)
        self._cleanup_bar.repository_spin.setValue(self._config.repository_cleanup_days)
        self._cleanup_bar.dependency_spin.valueChanged.connect(self._on_dependency_days_changed)
        self._cleanup_bar.repository_spin.valueChanged.connect(self._on_repository_days_changed)
        self._cleanup_bar.auto_clean_requested.connect(self.run_auto_cleanup)
        self._dependency_days_spin = self._cleanup_bar.dependency_spin
        self._repository_days_spin = self._cleanup_bar.repository_spin
        self._auto_clean_button = self._cleanup_bar.auto_clean_button
        self._cleanup_progress_bar = self._cleanup_bar.progress_bar

        divider = QFrame(self)
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setFrameShadow(QFrame.Shadow.Sunken)

        self._empty_page = EmptyStateWidget(self)

        self._tree_view = RepositoryTreeView(self)
        self._tree_view.set_repository_model(self._model)
        self._tree_view.customContextMenuRequested.connect(self._show_context_menu)
        self._tree_view.activated.connect(self._open_repository)

        self._content = QStackedWidget(self)
        self._content.addWidget(self._empty_page)
        self._content.addWidget(self._tree_view)
        self._content.setCurrentWidget(self._empty_page)

        central = QWidget(self)
        central_layout = QVBoxLayout(central)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)
        central_layout.addWidget(self._header_bar)
        central_layout.addWidget(self._cleanup_bar)
        central_layout.addWidget(divider)
        central_layout.addWidget(self._content, 1)
        self.setCentralWidget(central)

        self._scan_progress_label = QLabel(_("Scanning"), self)
        self._scan_progress_label.setObjectName("scanProgressLabel")
        self._scan_progress_label.setVisible(False)
        self._scan_progress_bar = QProgressBar(self)
        self._scan_progress_bar.setObjectName("scanProgressBar")
        self._scan_progress_bar.setFixedWidth(160)
        self._scan_progress_bar.setRange(0, 1)
        self._scan_progress_bar.setValue(0)
        self._scan_progress_bar.setVisible(False)
        self._scan_progress_bar.setAccessibleName(_("Scan progress"))
        self.statusBar().addPermanentWidget(self._scan_progress_label)
        self.statusBar().addPermanentWidget(self._scan_progress_bar)

        self._cleanup_status_progress_label = QLabel(_("Cleaning"), self)
        self._cleanup_status_progress_label.setObjectName("cleanupStatusProgressLabel")
        self._cleanup_status_progress_label.setVisible(False)
        self._cleanup_status_progress_bar = QProgressBar(self)
        self._cleanup_status_progress_bar.setObjectName("cleanupStatusProgressBar")
        self._cleanup_status_progress_bar.setFixedWidth(160)
        self._cleanup_status_progress_bar.setRange(0, 1)
        self._cleanup_status_progress_bar.setValue(0)
        self._cleanup_status_progress_bar.setVisible(False)
        self._cleanup_status_progress_bar.setAccessibleName(_("Cleanup progress"))
        self.statusBar().addPermanentWidget(self._cleanup_status_progress_label)
        self.statusBar().addPermanentWidget(self._cleanup_status_progress_bar)

    def _build_actions(self) -> None:
        scan_action = QAction(_("Scan Folder…"), self)
        scan_action.setShortcut(QKeySequence.StandardKey.Open)
        scan_action.triggered.connect(self.choose_folder)

        rescan_action = QAction(_("Rescan Folders"), self)
        rescan_action.setShortcut(QKeySequence.StandardKey.Refresh)
        rescan_action.triggered.connect(self.rescan_folders)

        remove_action = QAction(_("Remove Selected Folder"), self)
        remove_action.setShortcut(QKeySequence.StandardKey.Delete)
        remove_action.triggered.connect(self._remove_selected)
        self._remove_action = remove_action
        self._tree_view.addAction(remove_action)

        quit_action = QAction(_("Quit"), self)
        quit_action.setMenuRole(QAction.MenuRole.QuitRole)
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        quit_action.triggered.connect(self.close)

        sort_actions = [
            (
                _("Sort by Name"),
                RepositoryTreeModel.NameColumn,
                Qt.SortOrder.AscendingOrder,
            ),
            (
                _("Sort by Size"),
                RepositoryTreeModel.SizeColumn,
                Qt.SortOrder.DescendingOrder,
            ),
            (
                _("Sort by Last Modified"),
                RepositoryTreeModel.ModifiedColumn,
                Qt.SortOrder.DescendingOrder,
            ),
            (
                _("Sort by Dependencies"),
                RepositoryTreeModel.DepsColumn,
                Qt.SortOrder.DescendingOrder,
            ),
            (
                _("Sort by Uncommitted"),
                RepositoryTreeModel.UncommittedColumn,
                Qt.SortOrder.DescendingOrder,
            ),
            (
                _("Sort by Unpushed"),
                RepositoryTreeModel.UnpushedColumn,
                Qt.SortOrder.DescendingOrder,
            ),
            (
                _("Sort by Language"),
                RepositoryTreeModel.LanguageColumn,
                Qt.SortOrder.AscendingOrder,
            ),
        ]
        view_menu = self.menuBar().addMenu(_("&View"))
        for label, column, order in sort_actions:
            action = QAction(label, self)
            action.triggered.connect(
                lambda _checked=False, col=column, sort_order=order: self._tree_view.sortByColumn(
                    col, sort_order
                )
            )
            view_menu.addAction(action)

        about_action = QAction(_("About {app_name}").format(app_name=APP_NAME), self)
        about_action.setMenuRole(QAction.MenuRole.AboutRole)
        about_action.triggered.connect(self._show_about)

        file_menu = self.menuBar().addMenu(_("&File"))
        file_menu.addAction(scan_action)
        file_menu.addAction(rescan_action)
        file_menu.addAction(remove_action)
        file_menu.addSeparator()
        file_menu.addAction(quit_action)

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
        folders = list(self._config.folders)
        total = len(folders)
        if total > 0:
            self._show_scan_progress(0, total)
            QApplication.processEvents()
        nodes: list[RepositoryNode] = []
        for completed, folder in enumerate(folders, start=1):
            try:
                node = scan_folder_tree(folder, include_size=False)
            except OSError:
                pass
            else:
                nodes.append(apply_cached_metadata(node, self._cache))
            if total > 0:
                self._show_scan_progress(completed, total)
                QApplication.processEvents()
        return nodes

    def _refresh_folders(self, *, async_scan: bool = False) -> None:
        self._size_generation += 1
        generation = self._size_generation
        self._thread_pool.clear()
        if async_scan:
            folders = list(self._config.folders)
            if folders:
                self._show_scan_progress(0, len(folders))
            self._thread_pool.start(
                ScanWorker(
                    self._scan_signals,
                    generation,
                    folders,
                    self._cache,
                    scan=scan_folder_tree,
                )
            )
            return
        self._hide_scan_progress()
        nodes = self._scan_remembered_folders()
        self._apply_scanned_nodes(generation, nodes)

    def _set_scan_progress_visible(self, visible: bool) -> None:
        self._scan_progress_label.setVisible(visible)
        self._scan_progress_bar.setVisible(visible)

    def _show_scan_progress(self, completed: int, total: int) -> None:
        self._scan_progress_bar.setRange(0, total)
        self._scan_progress_bar.setValue(completed)
        self._set_scan_progress_visible(True)
        self.statusBar().showMessage(
            _("Scanning folders: {completed}/{total}").format(
                completed=completed,
                total=total,
            )
        )

    def _hide_scan_progress(self) -> None:
        progress_bar = getattr(self, "_scan_progress_bar", None)
        if progress_bar is not None:
            self._set_scan_progress_visible(False)

    @Slot(int, int, int)
    def _on_scan_progress(self, generation: int, completed: int, total: int) -> None:
        if generation != self._size_generation or total <= 0:
            return
        self._show_scan_progress(completed, total)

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
            self._size_progress_total = len(repositories_list)
            if repositories_list:
                self._scan_progress_bar.setRange(0, len(repositories_list))
                self._scan_progress_bar.setValue(0)
                self._set_scan_progress_visible(True)
            else:
                self._hide_scan_progress()
            for repository in repositories_list:
                self._thread_pool.start(
                    SizeWorker(
                        self._size_signals,
                        generation,
                        repository.path,
                        cached=self._cache.lookup(repository.path),
                    )
                )
        else:
            self._pending_size_jobs = 0
            self._size_progress_total = 0
            self._hide_scan_progress()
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
        if self._size_progress_total > 0:
            self._scan_progress_bar.setValue(self._size_progress_total - self._pending_size_jobs)
        if self._pending_size_jobs == 0:
            self._size_progress_total = 0
            self._hide_scan_progress()
            self._save_cache()

    def closeEvent(self, event: QCloseEvent) -> None:
        self._size_generation += 1
        self._cleanup_generation += 1
        self._thread_pool.clear()
        self._save_cache()
        super().closeEvent(event)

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
            f"<p>{_('Keep local Git repositories spotless by sweeping away stale projects.')}</p>"
            f"<p>{_('Application ID: {app_id}').format(app_id=APP_ID)}</p>",
        )
