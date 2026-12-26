import os
import shutil
import subprocess
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from PySide6.QtCore import QFile, Qt
from PySide6.QtGui import QAction, QColor, QIcon, QKeySequence
from PySide6.QtWidgets import QApplication, QHeaderView, QMessageBox, QScrollArea

from repomaid import APP_NAME, languages, repositories
from repomaid import cleanup_actions as cleanup_actions_module
from repomaid import window as window_module
from repomaid.cleanup import CleanupPlan, format_cleanup_plan
from repomaid.cleanup_confirm_dialog import CleanupConfirmDialog
from repomaid.config import Config
from repomaid.model import RepositoryTreeModel
from repomaid.repositories import Repository, format_size
from repomaid.window import MainWindow


@pytest.fixture(autouse=True)
def fake_trash(tmp_path: Path, monkeypatch):
    trash_dir = tmp_path / "fake-trash"
    trash_dir.mkdir(exist_ok=True)
    trashed_paths: list[str] = []

    def fake_move_to_trash(file_name: str) -> tuple[bool, str]:
        trashed_paths.append(file_name)
        source = Path(file_name)
        destination = trash_dir / source.name
        shutil.move(str(source), str(destination))
        return True, str(destination)

    monkeypatch.setattr(QFile, "moveToTrash", staticmethod(fake_move_to_trash))
    return trash_dir, trashed_paths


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


def test_macos_menu_roles_and_standard_delete_shortcut(qapp: QApplication, tmp_path: Path) -> None:
    window = MainWindow(config=Config(tmp_path / "config.json"))
    actions = {action.text(): action for action in window.findChildren(QAction)}

    assert actions["About Repo Maid"].menuRole() == QAction.MenuRole.AboutRole
    assert actions["Quit"].menuRole() == QAction.MenuRole.QuitRole
    assert actions["Remove Selected Folder"].shortcut() == QKeySequence(
        QKeySequence.StandardKey.Delete
    )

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
    assert wait_for(qapp, lambda: restored.repository_model.rowCount() == 1)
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


def test_window_cleanup_settings_and_auto_clean(qapp: QApplication, tmp_path: Path) -> None:
    root = tmp_path / "projects"
    now = datetime.now().astimezone()

    old_deps = root / "old-deps"
    (old_deps / ".git").mkdir(parents=True)
    (old_deps / "src").mkdir()
    (old_deps / "src" / "main.py").write_text("print('hello')\n", encoding="utf-8")
    (old_deps / "node_modules" / "pkg").mkdir(parents=True)
    (old_deps / "node_modules" / "pkg" / "index.js").write_text("module\n", encoding="utf-8")

    old_repo = root / "old-repo"
    (old_repo / ".git").mkdir(parents=True)
    (old_repo / "file.txt").write_text("old\n", encoding="utf-8")

    fresh = root / "fresh"
    (fresh / ".git").mkdir(parents=True)
    (fresh / "node_modules").mkdir()
    (fresh / "node_modules" / "index.js").write_text("module\n", encoding="utf-8")

    for path, age_days in ((old_deps, 10), (old_repo, 40), (fresh, 1)):
        timestamp = (now - timedelta(days=age_days)).timestamp()
        os.utime(path / ".git", (timestamp, timestamp))

    config_path = tmp_path / "config.json"
    config = Config(config_path)
    config.set_cleanup_days(5, 30)
    assert config.save()

    window = MainWindow(config=Config(config_path))
    assert window.dependency_cleanup_days == 5
    assert window.repository_cleanup_days == 30

    window._dependency_days_spin.setValue(60)
    assert window.repository_cleanup_days == 61
    assert Config(config_path).dependency_cleanup_days == 60
    assert Config(config_path).repository_cleanup_days == 61
    window.set_cleanup_days(5, 30)

    window.scan_folder(root)
    result = window.run_auto_cleanup()

    assert [repository.name for repository in result.cleaned_dependencies] == ["old-deps"]
    assert [repository.name for repository in result.cleaned_repositories] == ["old-repo"]
    assert not (old_deps / "node_modules").exists()
    assert (old_deps / "src" / "main.py").exists()
    assert not old_repo.exists()
    assert (fresh / "node_modules" / "index.js").exists()

    window.close()


def test_auto_clean_without_work_shows_message_box(
    qapp: QApplication, tmp_path: Path, monkeypatch
) -> None:
    root = tmp_path / "projects"
    fresh = root / "fresh"
    (fresh / ".git").mkdir(parents=True)

    config_path = tmp_path / "config.json"
    config = Config(config_path)
    config.set_cleanup_days(5, 30)
    assert config.save()

    window = MainWindow(config=Config(config_path))
    window.scan_folder(root)
    shown: list[tuple] = []
    monkeypatch.setattr(
        QMessageBox,
        "information",
        lambda *args, **kwargs: shown.append(args) or QMessageBox.StandardButton.Ok,
    )

    window._auto_clean_button.click()

    assert shown
    assert shown[0][1:] == ("Auto Clean", "Nothing to clean")
    window.close()


def test_preview_cleanup_skips_repositories_without_dependencies(
    qapp: QApplication, tmp_path: Path
) -> None:
    root = tmp_path / "projects"
    now = datetime.now().astimezone()
    without_deps = root / "without-deps"
    (without_deps / ".git").mkdir(parents=True)
    (without_deps / "src").mkdir()
    with_deps = root / "with-deps"
    (with_deps / ".git").mkdir(parents=True)
    (with_deps / "node_modules").mkdir()
    (with_deps / "node_modules" / "pkg.js").write_text("module\n", encoding="utf-8")
    for path in (without_deps, with_deps):
        timestamp = (now - timedelta(days=10)).timestamp()
        os.utime(path / ".git", (timestamp, timestamp))

    config_path = tmp_path / "config.json"
    config = Config(config_path)
    config.set_cleanup_days(5, 30)
    assert config.save()

    window = MainWindow(config=Config(config_path))
    window.scan_folder(root)

    plan = window.preview_cleanup()

    assert [repository.name for repository in plan.clean_dependencies] == ["with-deps"]
    window.close()


def test_auto_cleanup_runs_asynchronously_with_progress(
    qapp: QApplication, tmp_path: Path, monkeypatch
) -> None:
    root = tmp_path / "projects"
    now = datetime.now().astimezone()
    old_repo = root / "old-repo"
    (old_repo / ".git").mkdir(parents=True)
    (old_repo / "file.txt").write_text("old\n", encoding="utf-8")
    old_deps = root / "old-deps"
    (old_deps / ".git").mkdir(parents=True)
    (old_deps / "node_modules").mkdir()
    (old_deps / "node_modules" / "pkg.js").write_text("module\n", encoding="utf-8")
    for path, age_days in ((old_repo, 40), (old_deps, 10)):
        timestamp = (now - timedelta(days=age_days)).timestamp()
        os.utime(path / ".git", (timestamp, timestamp))

    config_path = tmp_path / "config.json"
    config = Config(config_path)
    config.set_cleanup_days(5, 30)
    assert config.save()

    window = MainWindow(config=Config(config_path))
    window.scan_folder(root)
    window.show()

    main_thread = threading.get_ident()
    worker_threads: list[int] = []
    original_execute = cleanup_actions_module.execute_cleanup

    def slow_execute(plan, *, progress=None):
        worker_threads.append(threading.get_ident())
        total = len(plan.clean_repositories) + len(plan.clean_dependencies)
        if progress is not None:
            progress(1, total)
        time.sleep(0.2)
        result = original_execute(plan)
        if progress is not None:
            progress(total, total)
        return result

    monkeypatch.setattr(cleanup_actions_module, "execute_cleanup", slow_execute)

    started = time.monotonic()
    result = window.run_auto_cleanup()
    assert time.monotonic() - started < 0.1
    assert window._cleanup_in_progress
    assert window._cleanup_progress_bar.isVisible()
    assert window._cleanup_status_progress_bar.isVisible()
    assert window._cleanup_status_progress_label.isVisible()
    assert window._cleanup_status_progress_label.text() == "Cleaning"
    assert not window._auto_clean_button.isEnabled()

    assert wait_for(qapp, lambda: window._cleanup_progress_bar.value() == 1)
    assert window._cleanup_progress_bar.maximum() == 2
    assert window._cleanup_status_progress_bar.value() == 1
    assert window._cleanup_status_progress_bar.maximum() == 2
    assert wait_for(qapp, lambda: not window._cleanup_in_progress)

    assert worker_threads and all(thread_id != main_thread for thread_id in worker_threads)
    assert [repository.name for repository in result.cleaned_repositories] == ["old-repo"]
    assert [repository.name for repository in result.cleaned_dependencies] == ["old-deps"]
    assert not old_repo.exists()
    assert not (old_deps / "node_modules").exists()
    assert not window._cleanup_progress_bar.isVisible()
    assert not window._cleanup_status_progress_bar.isVisible()
    assert not window._cleanup_status_progress_label.isVisible()
    assert window._auto_clean_button.isEnabled()
    window.close()


def test_last_modified_color_reflects_cleanup_status(qapp: QApplication, tmp_path: Path) -> None:
    root = tmp_path / "projects"
    now = datetime.now().astimezone()
    old_deps = root / "old-deps"
    old_repo = root / "old-repo"
    fresh = root / "fresh"
    for path in (old_deps, old_repo, fresh):
        (path / ".git").mkdir(parents=True)
    for path, age_days in ((old_deps, 10), (old_repo, 40), (fresh, 1)):
        timestamp = (now - timedelta(days=age_days)).timestamp()
        os.utime(path / ".git", (timestamp, timestamp))

    config_path = tmp_path / "config.json"
    config = Config(config_path)
    config.set_cleanup_days(5, 30)
    config.save()

    window = MainWindow(config=Config(config_path))
    window.scan_folder(root)

    model = window.repository_model
    root_index = model.index(0, 0)
    rows = {
        model.data(model.index(row, 0, root_index), Qt.ItemDataRole.DisplayRole): row
        for row in range(model.rowCount(root_index))
    }

    def modified_index(name: str):
        return model.index(rows[name], model.ModifiedColumn, root_index)

    assert model.data(modified_index("old-deps"), model.CleanupStatusRole) == "warning"
    assert model.data(modified_index("old-deps"), Qt.ItemDataRole.ForegroundRole) == (
        model.warning_color
    )
    assert model.data(modified_index("old-repo"), model.CleanupStatusRole) == "error"
    assert model.data(modified_index("old-repo"), Qt.ItemDataRole.ForegroundRole) == (
        model.error_color
    )
    assert model.data(modified_index("fresh"), model.CleanupStatusRole) == "none"
    assert model.data(modified_index("fresh"), Qt.ItemDataRole.ForegroundRole) is None
    assert model.warning_color != model.error_color
    assert isinstance(model.warning_color, QColor)

    window.set_cleanup_days(20, 50)
    assert model.data(modified_index("old-deps"), model.CleanupStatusRole) == "none"
    assert model.data(modified_index("old-deps"), Qt.ItemDataRole.ForegroundRole) is None
    assert model.data(modified_index("old-repo"), model.CleanupStatusRole) == "warning"
    assert model.data(modified_index("old-repo"), Qt.ItemDataRole.ForegroundRole) == (
        model.warning_color
    )

    window.close()


def _run_git(repository: Path, *arguments: str) -> None:
    subprocess.run(
        ["git", "-C", str(repository), *arguments],
        check=True,
        capture_output=True,
        text=True,
    )


def _init_git_repository(path: Path) -> None:
    path.mkdir(parents=True)
    _run_git(path, "init")
    _run_git(path, "config", "user.email", "test@example.com")
    _run_git(path, "config", "user.name", "Test User")


def test_repo_status_columns_and_cleanup_protection(qapp: QApplication, tmp_path: Path) -> None:
    root = tmp_path / "projects"
    now = datetime.now().astimezone()

    dirty = root / "dirty"
    _init_git_repository(dirty)
    (dirty / "tracked.txt").write_text("initial\n", encoding="utf-8")
    _run_git(dirty, "add", "tracked.txt")
    _run_git(dirty, "commit", "-m", "initial")
    (dirty / "tracked.txt").write_text("modified\n", encoding="utf-8")
    (dirty / "node_modules").mkdir()
    (dirty / "node_modules" / "pkg.js").write_text("module\n", encoding="utf-8")

    unpushed = root / "unpushed"
    _init_git_repository(unpushed)
    (unpushed / "tracked.txt").write_text("initial\n", encoding="utf-8")
    _run_git(unpushed, "add", "tracked.txt")
    _run_git(unpushed, "commit", "-m", "initial")

    stale = root / "stale"
    (stale / ".git").mkdir(parents=True)
    (stale / "old.txt").write_text("old\n", encoding="utf-8")

    for path, age_days in ((dirty, 10), (unpushed, 40), (stale, 40)):
        timestamp = (now - timedelta(days=age_days)).timestamp()
        os.utime(path / ".git", (timestamp, timestamp))

    config_path = tmp_path / "config.json"
    config = Config(config_path)
    config.set_cleanup_days(5, 30)
    config.save()

    window = MainWindow(config=Config(config_path))
    window.scan_folder(root)
    model = window.repository_model
    root_index = model.index(0, 0)

    def find_row(name: str) -> int:
        for row in range(model.rowCount(root_index)):
            index = model.index(row, 0, root_index)
            if model.data(index, Qt.ItemDataRole.DisplayRole) == name:
                return row
        raise AssertionError(f"Missing row: {name}")

    assert wait_for(
        qapp,
        lambda: (
            model.data(model.index(find_row("unpushed"), 0, root_index), model.UnpushedRole) is True
        ),
    )
    assert model.data(model.index(find_row("dirty"), 0, root_index), model.UncommittedRole)
    assert model.data(model.index(find_row("dirty"), 0, root_index), model.UnpushedRole)
    assert not model.data(model.index(find_row("unpushed"), 0, root_index), model.UncommittedRole)
    assert (
        model.data(
            model.index(find_row("unpushed"), model.UnpushedColumn, root_index),
            Qt.ItemDataRole.DisplayRole,
        )
        == "Yes"
    )
    assert (
        model.data(
            model.index(find_row("dirty"), model.UncommittedColumn, root_index),
            Qt.ItemDataRole.DisplayRole,
        )
        == "Yes"
    )
    assert (
        model.data(
            model.index(find_row("stale"), model.UncommittedColumn, root_index),
            Qt.ItemDataRole.DisplayRole,
        )
        == ""
    )
    assert (
        model.data(
            model.index(find_row("stale"), model.UnpushedColumn, root_index),
            Qt.ItemDataRole.DisplayRole,
        )
        == ""
    )

    result = window.run_auto_cleanup()
    assert [repository.name for repository in result.cleaned_repositories] == ["stale"]
    assert not stale.exists()
    assert dirty.exists()
    assert (dirty / "node_modules" / "pkg.js").exists()
    assert unpushed.exists()

    window.close()


def test_cache_seeds_cold_start_and_revalidates(
    qapp: QApplication, tmp_path: Path, monkeypatch
) -> None:
    root = tmp_path / "projects"
    repository = root / "repo"
    (repository / ".git").mkdir(parents=True)
    (repository / "data.bin").write_bytes(b"x" * 1024)
    (repository / "node_modules").mkdir()
    (repository / "node_modules" / "pkg.js").write_bytes(b"y" * 512)

    config_path = tmp_path / "config.json"
    window = MainWindow(config=Config(config_path))
    window.scan_folder(root)
    model = window.repository_model
    root_index = model.index(0, 0)
    repo_index = model.index(0, 0, root_index)
    assert wait_for(qapp, lambda: model.data(repo_index, model.SizeRole) == 1536)
    assert model.data(repo_index, model.DepsSizeRole) == 512
    window.close()

    config = Config(config_path)
    assert config.cache_path.exists()
    assert config.cache_path != config_path

    original_directory_size = repositories.directory_size
    original_dependencies_size = repositories.dependencies_size
    calls: list[Path] = []

    def tracked_directory_size(path: Path) -> int:
        calls.append(path)
        return original_directory_size(path)

    def tracked_dependencies_size(path: Path) -> int:
        calls.append(path)
        return original_dependencies_size(path)

    monkeypatch.setattr(repositories, "directory_size", tracked_directory_size)
    monkeypatch.setattr(repositories, "dependencies_size", tracked_dependencies_size)

    cold_window = MainWindow(config=Config(config_path))
    cold_model = cold_window.repository_model
    assert wait_for(qapp, lambda: cold_model.rowCount() == 1)
    cold_root_index = cold_model.index(0, 0)
    cold_repo_index = cold_model.index(0, 0, cold_root_index)
    assert cold_model.data(cold_repo_index, cold_model.SizeRole) == 1536
    assert cold_model.data(cold_repo_index, cold_model.DepsSizeRole) == 512

    deadline = time.monotonic() + 0.2
    while time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    assert calls == []
    cold_window.close()
    monkeypatch.undo()

    (repository / "data.bin").write_bytes(b"x" * 2048)
    refreshed_window = MainWindow(config=Config(config_path))
    refreshed_model = refreshed_window.repository_model
    assert wait_for(qapp, lambda: refreshed_model.rowCount() == 1)

    def refreshed_size() -> int | None:
        root_index = refreshed_model.index(0, 0)
        repo_index = refreshed_model.index(0, 0, root_index)
        return refreshed_model.data(repo_index, refreshed_model.SizeRole)

    assert wait_for(qapp, lambda: refreshed_size() == 2560)
    root_index = refreshed_model.index(0, 0)
    repo_index = refreshed_model.index(0, 0, root_index)
    assert refreshed_model.data(repo_index, refreshed_model.DepsSizeRole) == 512
    refreshed_window.close()


def test_language_column_is_detected_and_cached(
    qapp: QApplication, tmp_path: Path, monkeypatch
) -> None:
    root = tmp_path / "projects"
    repository = root / "repo"
    (repository / ".git").mkdir(parents=True)
    (repository / "src").mkdir()
    (repository / "src" / "main.py").write_text("print('hello')\n", encoding="utf-8")
    (repository / "src" / "extra.rs").write_text("fn main() {}\n", encoding="utf-8")

    config_path = tmp_path / "config.json"
    window = MainWindow(config=Config(config_path))
    window.scan_folder(root)
    model = window.repository_model
    root_index = model.index(0, 0)
    repo_index = model.index(0, 0, root_index)
    assert wait_for(qapp, lambda: model.data(repo_index, model.LanguageRole) == "Python")
    assert (
        model.data(
            model.index(0, model.LanguageColumn, root_index),
            Qt.ItemDataRole.DisplayRole,
        )
        == "Python"
    )
    window.close()

    calls: list[Path] = []
    original_detect = languages.detect_main_language

    def tracked_detect(path: Path) -> str:
        calls.append(path)
        return original_detect(path)

    monkeypatch.setattr(languages, "detect_main_language", tracked_detect)

    cold_window = MainWindow(config=Config(config_path))
    cold_model = cold_window.repository_model
    assert wait_for(qapp, lambda: cold_model.rowCount() == 1)
    cold_root_index = cold_model.index(0, 0)
    cold_repo_index = cold_model.index(0, 0, cold_root_index)
    assert cold_model.data(cold_repo_index, cold_model.LanguageRole) == "Python"
    deadline = time.monotonic() + 0.2
    while time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    assert calls == []
    cold_window.close()


def test_cleanup_confirmation_shows_details_and_estimated_space(
    qapp: QApplication, tmp_path: Path, monkeypatch
) -> None:
    root = tmp_path / "projects"
    now = datetime.now().astimezone()
    old_deps = root / "old-deps"
    (old_deps / ".git").mkdir(parents=True)
    (old_deps / "src").mkdir()
    (old_deps / "src" / "main.py").write_bytes(b"x" * 50)
    (old_deps / "node_modules").mkdir()
    (old_deps / "node_modules" / "pkg.js").write_bytes(b"y" * 2048)

    old_repo = root / "old-repo"
    (old_repo / ".git").mkdir(parents=True)
    (old_repo / "file.txt").write_bytes(b"z" * 100)

    for path, age_days in ((old_deps, 10), (old_repo, 40)):
        timestamp = (now - timedelta(days=age_days)).timestamp()
        os.utime(path / ".git", (timestamp, timestamp))

    config_path = tmp_path / "config.json"
    config = Config(config_path)
    config.set_cleanup_days(5, 30)
    config.save()

    window = MainWindow(config=Config(config_path))
    window.scan_folder(root)
    model = window.repository_model
    root_index = model.index(0, 0)

    def row_for(name: str) -> int:
        for row in range(model.rowCount(root_index)):
            if model.data(model.index(row, 0, root_index)) == name:
                return row
        raise AssertionError(name)

    assert wait_for(
        qapp,
        lambda: (
            model.data(model.index(row_for("old-deps"), 0, root_index), model.SizeRole) == 2098
            and model.data(model.index(row_for("old-repo"), 0, root_index), model.SizeRole) == 100
        ),
    )

    plan = window.preview_cleanup()
    assert plan.clean_repositories[0].name == "old-repo"
    assert plan.clean_dependencies[0].name == "old-deps"
    assert plan.freed_bytes == 2148
    details = format_cleanup_plan(plan)
    assert f"Estimated space to free: {format_size(2148)}" in details
    assert str(old_repo) in details
    assert str(old_deps) in details
    assert "node_modules" in details

    captured: dict[str, str] = {}

    def cancel_question(parent, title, message, buttons, default_button):
        captured["message"] = message
        return QMessageBox.StandardButton.Cancel

    monkeypatch.setattr(QMessageBox, "question", cancel_question)
    cancelled = window.run_auto_cleanup()
    assert not cancelled.changed
    assert old_repo.exists()
    assert (old_deps / "node_modules" / "pkg.js").exists()
    assert "Estimated space to free" in captured["message"]
    assert str(old_repo) in captured["message"]
    assert str(old_deps) in captured["message"]
    assert "Proceed with cleanup?" in captured["message"]

    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args, **kwargs: QMessageBox.StandardButton.Yes,
    )
    result = window.run_auto_cleanup()
    assert [repository.name for repository in result.cleaned_repositories] == ["old-repo"]
    assert [repository.name for repository in result.cleaned_dependencies] == ["old-deps"]
    assert not old_repo.exists()
    assert not (old_deps / "node_modules").exists()
    assert (old_deps / "src" / "main.py").exists()

    window.close()


def test_cleanup_confirm_dialog_has_scrollable_details(qapp: QApplication, tmp_path: Path) -> None:
    now = datetime.now().astimezone()
    repositories = [
        Repository(
            tmp_path / f"old-{index}",
            now - timedelta(days=10),
            size=1024,
            deps_size=512,
        )
        for index in range(30)
    ]
    plan = CleanupPlan(
        clean_dependencies=tuple(repositories[:20]),
        clean_repositories=tuple(repositories[20:]),
    )

    dialog = CleanupConfirmDialog(plan)

    assert isinstance(dialog.scroll_area, QScrollArea)
    assert dialog.scroll_area.widgetResizable()
    assert dialog.scroll_area.verticalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAsNeeded
    assert dialog.details_label.wordWrap()
    assert dialog.summary_label.text() == (
        f"Estimated space to free: {format_size(plan.freed_bytes)}"
    )
    assert str(tmp_path / "old-0") in dialog.details_text
    assert str(tmp_path / "old-20") in dialog.details_text
    dialog.close()


def test_auto_clean_button_has_icon(qapp: QApplication, tmp_path: Path, monkeypatch) -> None:
    requested: list[str] = []

    def fake_from_theme(name: str, *args):
        requested.append(name)
        icon = QIcon()
        pixmap = qapp.style().standardIcon(qapp.style().StandardPixmap.SP_FileIcon).pixmap(16, 16)
        icon.addPixmap(pixmap)
        return icon

    monkeypatch.setattr(QIcon, "fromTheme", staticmethod(fake_from_theme))

    window = MainWindow(config=Config(tmp_path / "config.json"))
    assert not window._auto_clean_button.icon().isNull()
    assert "edit-clear-history" in requested
    window.close()


def test_repository_context_menu_cleans_dependencies_and_trashes_repo(
    qapp: QApplication, tmp_path: Path, fake_trash
) -> None:
    trash_dir, trashed_paths = fake_trash

    root = tmp_path / "projects"
    repository_path = root / "repo"
    (repository_path / ".git").mkdir(parents=True)
    (repository_path / "src").mkdir()
    (repository_path / "src" / "main.py").write_text("print('hello')\n", encoding="utf-8")
    (repository_path / "node_modules" / "pkg").mkdir(parents=True)
    (repository_path / "node_modules" / "pkg" / "index.js").write_text("module\n", encoding="utf-8")

    window = MainWindow(config=Config(tmp_path / "config.json"))
    window.scan_folder(root)
    model = window.repository_model
    root_index = model.index(0, 0)
    repo_index = model.index(0, 0, root_index)

    menu = window._build_context_menu(repo_index)
    actions = {action.text(): action for action in menu.actions() if not action.isSeparator()}
    assert {
        "Open Repository",
        "Clean Dependencies",
        "Delete Repository",
    } <= set(actions)
    assert "Remove Folder" not in actions

    actions["Clean Dependencies"].trigger()
    assert not (repository_path / "node_modules").exists()
    assert (repository_path / "src" / "main.py").exists()

    actions["Delete Repository"].trigger()
    assert not repository_path.exists()
    assert trashed_paths == [str(repository_path.resolve())]
    assert (trash_dir / "repo").is_dir()

    window.close()


def test_remove_folder_only_available_on_top_level_folders(
    qapp: QApplication, tmp_path: Path
) -> None:
    root = tmp_path / "projects"
    (root / "group" / "repo" / ".git").mkdir(parents=True)
    (root / "repo-a" / ".git").mkdir(parents=True)

    window = MainWindow(config=Config(tmp_path / "config.json"))
    window.scan_folder(root)
    model = window.repository_model
    root_index = model.index(0, 0)

    root_actions = {
        action.text(): action
        for action in window._build_context_menu(root_index).actions()
        if not action.isSeparator()
    }
    assert "Remove Folder" in root_actions

    group_index = next(
        model.index(row, 0, root_index)
        for row in range(model.rowCount(root_index))
        if model.data(model.index(row, 0, root_index)) == "group"
    )
    child_actions = {
        action.text(): action
        for action in window._build_context_menu(group_index).actions()
        if not action.isSeparator()
    }
    assert "Remove Folder" not in child_actions

    repo_index = next(
        model.index(row, 0, root_index)
        for row in range(model.rowCount(root_index))
        if model.data(model.index(row, 0, root_index)) == "repo-a"
    )
    repo_actions = {
        action.text(): action
        for action in window._build_context_menu(repo_index).actions()
        if not action.isSeparator()
    }
    assert "Remove Folder" not in repo_actions

    window.close()


def test_startup_scan_runs_off_main_thread_without_blocking(
    qapp: QApplication, tmp_path: Path, monkeypatch
) -> None:
    root = tmp_path / "projects"
    (root / "repo" / ".git").mkdir(parents=True)
    config_path = tmp_path / "config.json"
    config = Config(config_path)
    config.add_folder(root)
    assert config.save()

    main_thread = threading.get_ident()
    scan_threads: list[int] = []
    original_scan = window_module.scan_folder_tree

    def slow_scan(folder: Path, *, include_size: bool = False, max_depth: int = 2):
        scan_threads.append(threading.get_ident())
        time.sleep(0.15)
        return original_scan(folder, include_size=include_size, max_depth=max_depth)

    monkeypatch.setattr(window_module, "scan_folder_tree", slow_scan)

    started = time.monotonic()
    window = MainWindow(config=Config(config_path))
    elapsed = time.monotonic() - started
    assert elapsed < 0.1
    assert window.repository_model.rowCount() == 0

    assert wait_for(qapp, lambda: window.repository_model.rowCount() == 1)
    assert scan_threads and all(thread_id != main_thread for thread_id in scan_threads)
    window.close()


def test_startup_scan_shows_progress_in_status_bar(
    qapp: QApplication, tmp_path: Path, monkeypatch
) -> None:
    first = tmp_path / "first"
    (first / "repo-a" / ".git").mkdir(parents=True)
    second = tmp_path / "second"
    (second / "repo-b" / ".git").mkdir(parents=True)
    config_path = tmp_path / "config.json"
    config = Config(config_path)
    config.add_folder(first)
    config.add_folder(second)
    assert config.save()

    original_scan = window_module.scan_folder_tree

    def slow_scan(folder: Path, *, include_size: bool = False, max_depth: int = 2):
        time.sleep(0.1)
        return original_scan(folder, include_size=include_size, max_depth=max_depth)

    monkeypatch.setattr(window_module, "scan_folder_tree", slow_scan)

    window = MainWindow(config=Config(config_path))
    assert window.statusBar().currentMessage() == "Scanning folders: 0/2"
    assert window._scan_progress_bar.maximum() == 2
    assert window._scan_progress_bar.value() == 0
    assert not window._scan_progress_bar.isHidden()

    assert window._scan_progress_label.text() == "Scanning"
    assert not window._scan_progress_label.isHidden()
    assert wait_for(qapp, lambda: window.statusBar().currentMessage() == "Scanning folders: 1/2")
    assert wait_for(qapp, lambda: window.repository_model.rowCount() == 2)
    assert wait_for(qapp, lambda: window._scan_progress_bar.isHidden())
    assert window._scan_progress_label.isHidden()
    assert window.statusBar().currentMessage() == "Found 2 repositories in 2 folders"
    window.close()


def test_add_folder_scan_shows_progress_bar(
    qapp: QApplication, tmp_path: Path, monkeypatch
) -> None:
    root = tmp_path / "projects"
    (root / "repo" / ".git").mkdir(parents=True)
    window = MainWindow(config=Config(tmp_path / "config.json"))

    observed: list[tuple[bool, str, int, int]] = []
    original_scan = window_module.scan_folder_tree

    def slow_scan(folder: Path, *, include_size: bool = False, max_depth: int = 2):
        observed.append(
            (
                window._scan_progress_bar.isHidden(),
                window.statusBar().currentMessage(),
                window._scan_progress_bar.value(),
                window._scan_progress_bar.maximum(),
            )
        )
        return original_scan(folder, include_size=include_size, max_depth=max_depth)

    monkeypatch.setattr(window_module, "scan_folder_tree", slow_scan)

    window.scan_folder(root)

    assert observed == [(False, "Scanning folders: 0/1", 0, 1)]
    assert not window._scan_progress_bar.isHidden()
    assert window.repository_model.rowCount() == 1
    assert wait_for(qapp, lambda: window._scan_progress_bar.isHidden())
    window.close()


def test_cached_tree_loads_synchronously_and_refreshes_in_background(
    qapp: QApplication, tmp_path: Path, monkeypatch
) -> None:
    root = tmp_path / "projects"
    repository_path = root / "repo"
    (repository_path / ".git").mkdir(parents=True)
    (repository_path / "data.bin").write_bytes(b"x" * 100)

    config_path = tmp_path / "config.json"
    window = MainWindow(config=Config(config_path))
    window.scan_folder(root)
    window.close()
    assert Config(config_path).cache_path.exists()

    scan_threads: list[int] = []
    original_scan = window_module.scan_folder_tree

    def slow_scan(folder: Path, *, include_size: bool = False, max_depth: int = 2):
        scan_threads.append(threading.get_ident())
        time.sleep(0.05)
        return original_scan(folder, include_size=include_size, max_depth=max_depth)

    monkeypatch.setattr(window_module, "scan_folder_tree", slow_scan)

    started = time.monotonic()
    restored = MainWindow(config=Config(config_path))
    elapsed = time.monotonic() - started
    assert elapsed < 0.1

    model = restored.repository_model
    assert model.rowCount() == 1

    def repo_size() -> int | None:
        root_index = model.index(0, 0)
        repo_index = model.index(0, 0, root_index)
        return model.data(repo_index, model.SizeRole)

    assert wait_for(qapp, lambda: repo_size() == 100)
    assert scan_threads
    assert all(thread_id != threading.get_ident() for thread_id in scan_threads)
    restored.close()


def test_tree_columns_avoid_resize_to_contents(qapp: QApplication, tmp_path: Path) -> None:
    window = MainWindow(config=Config(tmp_path / "config.json"))
    header = window._tree_view.header()

    assert (
        header.sectionResizeMode(RepositoryTreeModel.NameColumn) == QHeaderView.ResizeMode.Stretch
    )
    for column in RepositoryTreeModel.Columns:
        if column == RepositoryTreeModel.NameColumn:
            continue
        assert header.sectionResizeMode(column) != QHeaderView.ResizeMode.ResizeToContents

    window.close()
