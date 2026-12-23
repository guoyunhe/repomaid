from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QModelIndex, QStandardPaths, Qt, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QFont, QKeySequence, QPalette
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListView,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from repomaid import APP_DESCRIPTION, APP_ID, APP_NAME, __version__
from repomaid.model import RepositoryListModel
from repomaid.repositories import find_repositories
from repomaid.resources import app_icon


class MainWindow(QMainWindow):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._model = RepositoryListModel(self)

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.setMinimumSize(720, 480)
        self.resize(880, 600)

        self._build_ui()
        self._build_actions()
        self.statusBar().showMessage("Choose a folder to scan for Git repositories.")

    @property
    def repository_model(self) -> RepositoryListModel:
        return self._model

    def _build_ui(self) -> None:
        header_icon = QLabel(self)
        header_icon.setPixmap(app_icon().pixmap(64, 64))
        header_icon.setAlignment(Qt.AlignmentFlag.AlignTop)

        title = QLabel(APP_NAME, self)
        title_font = title.font()
        title_font.setPointSize(20)
        title_font.setWeight(QFont.Weight.DemiBold)
        title.setFont(title_font)

        subtitle = QLabel(APP_DESCRIPTION, self)
        subtitle.setWordWrap(True)
        subtitle.setForegroundRole(QPalette.ColorRole.PlaceholderText)

        text_layout = QVBoxLayout()
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(4)
        text_layout.addWidget(title)
        text_layout.addWidget(subtitle)

        self._scan_button = QPushButton("Scan Folder…", self)
        self._scan_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DirOpenIcon))
        self._scan_button.setAutoDefault(False)
        self._scan_button.setAccessibleName("Scan folder for Git repositories")
        self._scan_button.clicked.connect(self.choose_folder)

        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(32, 24, 32, 16)
        header_layout.setSpacing(16)
        header_layout.addWidget(header_icon)
        header_layout.addLayout(text_layout, 1)
        header_layout.addWidget(self._scan_button, 0, Qt.AlignmentFlag.AlignTop)

        divider = QFrame(self)
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setFrameShadow(QFrame.Shadow.Sunken)

        empty_title = QLabel("No repositories yet", self)
        empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_font = empty_title.font()
        empty_font.setPointSize(14)
        empty_font.setWeight(QFont.Weight.DemiBold)
        empty_title.setFont(empty_font)

        empty_hint = QLabel(
            "Choose a folder and Repo Maid will look for Git repositories inside it.", self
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

        self._list_view = QListView(self)
        self._list_view.setModel(self._model)
        self._list_view.setAlternatingRowColors(True)
        self._list_view.setSelectionBehavior(QListView.SelectionBehavior.SelectRows)
        self._list_view.setEditTriggers(QListView.EditTrigger.NoEditTriggers)
        self._list_view.setUniformItemSizes(True)
        self._list_view.setAccessibleName("Git repositories")
        self._list_view.activated.connect(self._open_repository)

        self._content = QStackedWidget(self)
        self._content.addWidget(empty_page)
        self._content.addWidget(self._list_view)
        self._content.setCurrentWidget(empty_page)

        central = QWidget(self)
        central_layout = QVBoxLayout(central)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)
        central_layout.addLayout(header_layout)
        central_layout.addWidget(divider)
        central_layout.addWidget(self._content, 1)
        self.setCentralWidget(central)

    def _build_actions(self) -> None:
        scan_action = QAction("Scan Folder…", self)
        scan_action.setShortcut(QKeySequence.StandardKey.Open)
        scan_action.triggered.connect(self.choose_folder)

        quit_action = QAction("Quit", self)
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        quit_action.triggered.connect(self.close)

        about_action = QAction(f"About {APP_NAME}", self)
        about_action.triggered.connect(self._show_about)

        file_menu = self.menuBar().addMenu("&File")
        file_menu.addAction(scan_action)
        file_menu.addSeparator()
        file_menu.addAction(quit_action)

        help_menu = self.menuBar().addMenu("&Help")
        help_menu.addAction(about_action)

    def choose_folder(self) -> None:
        start = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.HomeLocation)
        folder = QFileDialog.getExistingDirectory(self, "Scan for Git repositories", start)
        if folder:
            self.scan_folder(Path(folder))

    def scan_folder(self, folder: Path) -> None:
        try:
            repositories = find_repositories(folder)
        except OSError as error:
            QMessageBox.warning(self, "Scan failed", str(error))
            return

        self._model.set_repositories(repositories)
        self._content.setCurrentWidget(self._list_view if repositories else self._empty_page)
        self._scan_button.setText("Rescan Folder…" if repositories else "Scan Folder…")

        count = len(repositories)
        noun = "repository" if count == 1 else "repositories"
        self.statusBar().showMessage(f"Found {count} {noun} in {folder}")

    def _open_repository(self, index: QModelIndex) -> None:
        if not index.isValid():
            return
        repository = self._model.repository_at(index.row())
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(repository.path)))

    def _show_about(self) -> None:
        QMessageBox.about(
            self,
            f"About {APP_NAME}",
            f"<h3>{APP_NAME} {__version__}</h3>"
            f"<p>{APP_DESCRIPTION}</p>"
            f"<p>Application ID: {APP_ID}</p>",
        )
