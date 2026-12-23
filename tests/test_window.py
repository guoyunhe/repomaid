from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from repomaid import APP_NAME
from repomaid.config import Config
from repomaid.window import MainWindow


def test_main_window_starts_empty(qapp: QApplication, tmp_path: Path) -> None:
    window = MainWindow(config=Config(tmp_path / "config.json"))

    assert window.windowTitle() == APP_NAME
    assert window.repository_model.rowCount() == 0

    window.close()


def test_scan_folder_populates_tree_model(qapp: QApplication, tmp_path: Path) -> None:
    root = tmp_path / "projects"
    repository_path = root / "repo-a"
    (repository_path / ".git").mkdir(parents=True)
    nested_repository_path = root / "group" / "repo-b"
    (nested_repository_path / ".git").mkdir(parents=True)

    window = MainWindow(config=Config(tmp_path / "config.json"))
    window.scan_folder(root)

    model = window.repository_model
    assert model.rowCount() == 1
    root_index = model.index(0, 0)
    assert model.data(root_index, Qt.ItemDataRole.DisplayRole) == "projects"

    children = {
        model.data(model.index(row, 0, root_index), Qt.ItemDataRole.DisplayRole): row
        for row in range(model.rowCount(root_index))
    }
    assert set(children) == {"repo-a", "group"}

    repo_index = model.index(children["repo-a"], 0, root_index)
    assert model.data(repo_index, Qt.ItemDataRole.ToolTipRole) == str(repository_path.resolve())

    group_index = model.index(children["group"], 0, root_index)
    nested_index = model.index(0, 0, group_index)
    assert model.data(nested_index, Qt.ItemDataRole.DisplayRole) == "repo-b"
    assert model.data(nested_index, Qt.ItemDataRole.ToolTipRole) == str(
        nested_repository_path.resolve()
    )

    window.close()


def test_scanned_folders_are_remembered_and_removable(qapp: QApplication, tmp_path: Path) -> None:
    root = tmp_path / "projects"
    (root / "repo-a" / ".git").mkdir(parents=True)
    config_path = tmp_path / "config.json"

    window = MainWindow(config=Config(config_path))
    window.scan_folder(root)
    window.close()

    restored = MainWindow(config=Config(config_path))
    assert restored.remembered_folders == (root.resolve(),)
    assert restored.repository_model.rowCount() == 1
    assert restored.repository_model.index(0, 0).isValid()

    restored.remove_folder(root)
    assert restored.remembered_folders == ()
    assert restored.repository_model.rowCount() == 0
    restored.close()

    assert Config(config_path).folders == ()
