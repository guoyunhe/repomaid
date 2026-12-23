from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from repomaid import APP_NAME
from repomaid.window import MainWindow


def test_main_window_starts_empty(qapp: QApplication) -> None:
    window = MainWindow()

    assert window.windowTitle() == APP_NAME
    assert window.repository_model.rowCount() == 0

    window.close()


def test_scan_folder_populates_model(qapp: QApplication, tmp_path: Path) -> None:
    repository_path = tmp_path / "repo-a"
    (repository_path / ".git").mkdir(parents=True)

    window = MainWindow()
    window.scan_folder(tmp_path)

    model = window.repository_model
    assert model.rowCount() == 1
    index = model.index(0, 0)
    assert model.data(index, Qt.ItemDataRole.DisplayRole) == "repo-a"
    assert model.data(index, Qt.ItemDataRole.ToolTipRole) == str(repository_path.resolve())

    window.close()
