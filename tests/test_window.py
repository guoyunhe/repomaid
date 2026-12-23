import os
import threading
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from repomaid import APP_NAME, repositories
from repomaid.config import Config
from repomaid.model import RepositoryTreeModel
from repomaid.window import MainWindow


def wait_for(qapp: QApplication, predicate, timeout: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        qapp.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    qapp.processEvents()
    return predicate()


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
    assert model.data(model.index(children["repo-a"], 1, root_index), Qt.ItemDataRole.DisplayRole)

    window.close()


def test_tree_model_shows_and_sorts_repository_size(qapp: QApplication, tmp_path: Path) -> None:
    root = tmp_path / "projects"
    small = root / "small"
    large = root / "large"
    (small / ".git").mkdir(parents=True)
    (small / "data.bin").write_bytes(b"x" * 100)
    (large / ".git").mkdir(parents=True)
    (large / "data.bin").write_bytes(b"x" * 3072)

    window = MainWindow(config=Config(tmp_path / "config.json"))
    window.scan_folder(root)

    model = window.repository_model
    root_index = model.index(0, 0)
    assert wait_for(
        qapp,
        lambda: model.data(model.index(0, 0, root_index), model.SizeRole) == 3072,
    )
    size_index = model.index(0, 1, root_index)
    assert model.data(size_index, Qt.ItemDataRole.DisplayRole) == "3.0 KB"

    model.sort(model.SizeColumn, Qt.SortOrder.DescendingOrder)
    names = [
        model.data(model.index(row, 0, root_index), Qt.ItemDataRole.DisplayRole)
        for row in range(model.rowCount(root_index))
    ]
    assert names == ["large", "small"]

    model.sort(model.SizeColumn, Qt.SortOrder.AscendingOrder)
    names = [
        model.data(model.index(row, 0, root_index), Qt.ItemDataRole.DisplayRole)
        for row in range(model.rowCount(root_index))
    ]
    assert names == ["small", "large"]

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


def test_size_calculation_runs_in_worker_thread(
    qapp: QApplication, tmp_path: Path, monkeypatch
) -> None:
    root = tmp_path / "projects"
    repo = root / "repo"
    (repo / ".git").mkdir(parents=True)
    (repo / "data.bin").write_bytes(b"x" * 1024)
    main_thread = threading.get_ident()
    worker_threads: list[int] = []
    original_directory_size = repositories.directory_size

    def slow_directory_size(path: Path) -> int:
        worker_threads.append(threading.get_ident())
        time.sleep(0.25)
        return original_directory_size(path)

    monkeypatch.setattr(repositories, "directory_size", slow_directory_size)

    window = MainWindow(config=Config(tmp_path / "config.json"))
    started = time.monotonic()
    window.scan_folder(root)
    elapsed = time.monotonic() - started
    assert elapsed < 0.2

    model = window.repository_model
    root_index = model.index(0, 0)
    repo_index = model.index(0, 0, root_index)
    assert wait_for(qapp, lambda: model.data(repo_index, model.SizeRole) == 1024)
    assert worker_threads
    assert all(thread_id != main_thread for thread_id in worker_threads)

    window.close()


def test_tree_resorts_by_size_as_results_arrive(qapp: QApplication, tmp_path: Path) -> None:
    root = tmp_path / "projects"
    small = root / "small"
    large = root / "large"
    (small / ".git").mkdir(parents=True)
    (small / "data.bin").write_bytes(b"x" * 100)
    (large / ".git").mkdir(parents=True)
    (large / "data.bin").write_bytes(b"x" * 5000)

    window = MainWindow(config=Config(tmp_path / "config.json"))
    window._tree_view.sortByColumn(RepositoryTreeModel.SizeColumn, Qt.SortOrder.DescendingOrder)
    window.scan_folder(root)

    model = window.repository_model
    root_index = model.index(0, 0)
    assert wait_for(
        qapp,
        lambda: (
            {
                model.data(model.index(row, 0, root_index), model.SizeRole)
                for row in range(model.rowCount(root_index))
            }
            == {100, 5000}
        ),
    )
    names = [
        model.data(model.index(row, 0, root_index), Qt.ItemDataRole.DisplayRole)
        for row in range(model.rowCount(root_index))
    ]
    assert names == ["large", "small"]

    window.close()


def test_tree_model_shows_and_sorts_last_modified(qapp: QApplication, tmp_path: Path) -> None:
    root = tmp_path / "projects"
    old = root / "old"
    new = root / "new"
    (old / ".git").mkdir(parents=True)
    (new / ".git").mkdir(parents=True)
    old_timestamp = 1_700_000_000
    new_timestamp = 1_700_100_000
    os.utime(old / ".git", (old_timestamp, old_timestamp))
    os.utime(new / ".git", (new_timestamp, new_timestamp))

    window = MainWindow(config=Config(tmp_path / "config.json"))
    window.scan_folder(root)

    model = window.repository_model
    root_index = model.index(0, 0)
    expected_old = datetime.fromtimestamp(old_timestamp).astimezone().strftime("%Y-%m-%d %H:%M")
    expected_new = datetime.fromtimestamp(new_timestamp).astimezone().strftime("%Y-%m-%d %H:%M")
    assert (
        model.data(model.index(0, model.ModifiedColumn), Qt.ItemDataRole.DisplayRole)
        == expected_new
    )

    rows = {
        model.data(model.index(row, 0, root_index), Qt.ItemDataRole.DisplayRole): row
        for row in range(model.rowCount(root_index))
    }
    assert (
        model.data(
            model.index(rows["old"], model.ModifiedColumn, root_index),
            Qt.ItemDataRole.DisplayRole,
        )
        == expected_old
    )
    assert (
        model.data(
            model.index(rows["new"], model.ModifiedColumn, root_index),
            Qt.ItemDataRole.DisplayRole,
        )
        == expected_new
    )

    model.sort(model.ModifiedColumn, Qt.SortOrder.DescendingOrder)
    names = [
        model.data(model.index(row, 0, root_index), Qt.ItemDataRole.DisplayRole)
        for row in range(model.rowCount(root_index))
    ]
    assert names == ["new", "old"]

    model.sort(model.ModifiedColumn, Qt.SortOrder.AscendingOrder)
    names = [
        model.data(model.index(row, 0, root_index), Qt.ItemDataRole.DisplayRole)
        for row in range(model.rowCount(root_index))
    ]
    assert names == ["old", "new"]

    window.close()


def test_tree_model_shows_and_sorts_dependency_size(qapp: QApplication, tmp_path: Path) -> None:
    root = tmp_path / "projects"
    heavy = root / "heavy"
    light = root / "light"
    (heavy / ".git").mkdir(parents=True)
    (heavy / "node_modules" / "pkg").mkdir(parents=True)
    (heavy / "node_modules" / "pkg" / "index.js").write_bytes(b"x" * 2048)
    (heavy / "vendor").mkdir()
    (heavy / "vendor" / "lib.bin").write_bytes(b"x" * 512)
    (light / ".git").mkdir(parents=True)
    (light / "node_modules").mkdir()
    (light / "node_modules" / "small.js").write_bytes(b"x" * 100)

    window = MainWindow(config=Config(tmp_path / "config.json"))
    window.scan_folder(root)

    model = window.repository_model
    root_index = model.index(0, 0)
    assert wait_for(
        qapp,
        lambda: (
            {
                model.data(model.index(row, 0, root_index), model.DepsSizeRole)
                for row in range(model.rowCount(root_index))
            }
            == {100, 2560}
        ),
    )
    assert model.data(model.index(0, model.DepsColumn), model.DepsSizeRole) == 2660

    rows = {
        model.data(model.index(row, 0, root_index), Qt.ItemDataRole.DisplayRole): row
        for row in range(model.rowCount(root_index))
    }
    assert (
        model.data(
            model.index(rows["heavy"], model.DepsColumn, root_index),
            Qt.ItemDataRole.DisplayRole,
        )
        == "2.5 KB"
    )

    model.sort(model.DepsColumn, Qt.SortOrder.DescendingOrder)
    names = [
        model.data(model.index(row, 0, root_index), Qt.ItemDataRole.DisplayRole)
        for row in range(model.rowCount(root_index))
    ]
    assert names == ["heavy", "light"]

    model.sort(model.DepsColumn, Qt.SortOrder.AscendingOrder)
    names = [
        model.data(model.index(row, 0, root_index), Qt.ItemDataRole.DisplayRole)
        for row in range(model.rowCount(root_index))
    ]
    assert names == ["light", "heavy"]

    window.close()
