import os
from pathlib import Path

import pytest

from repomaid.repositories import (
    RepositoryFolder,
    directory_size,
    find_repositories,
    scan_folder_tree,
    windows_long_path,
)


def test_find_repositories_discovers_repositories(tmp_path: Path) -> None:
    (tmp_path / "alpha" / ".git").mkdir(parents=True)
    (tmp_path / "group" / "beta" / ".git").mkdir(parents=True)
    (tmp_path / ".hidden" / ".git").mkdir(parents=True)
    (tmp_path / "not-a-repo").mkdir()

    repositories = find_repositories(tmp_path, max_depth=1)
    assert [repository.name for repository in repositories] == ["alpha"]

    repositories = find_repositories(tmp_path, max_depth=2)
    assert {repository.name for repository in repositories} == {"alpha", "beta"}


def test_find_repositories_accepts_root_repository(tmp_path: Path) -> None:
    (tmp_path / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")

    repositories = find_repositories(tmp_path)

    assert [repository.path for repository in repositories] == [tmp_path.resolve()]


def test_find_repositories_rejects_non_directory(tmp_path: Path) -> None:
    file_path = tmp_path / "file.txt"
    file_path.write_text("not a directory", encoding="utf-8")

    with pytest.raises(NotADirectoryError):
        find_repositories(file_path)


def test_scan_folder_tree_groups_repositories_by_folder(tmp_path: Path) -> None:
    (tmp_path / "alpha" / ".git").mkdir(parents=True)
    (tmp_path / "group" / "beta" / ".git").mkdir(parents=True)
    (tmp_path / "empty").mkdir()

    tree = scan_folder_tree(tmp_path)

    assert isinstance(tree, RepositoryFolder)
    names = [node.name for node in tree.children]
    assert names == ["alpha", "group"]
    group = tree.children[1]
    assert isinstance(group, RepositoryFolder)
    assert [node.name for node in group.children] == ["beta"]


def test_scan_folder_tree_records_repository_size(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    (repo / "source.bin").write_bytes(b"x" * 1024)
    (repo / ".git" / "object").write_bytes(b"y" * 512)

    tree = scan_folder_tree(tmp_path)

    assert isinstance(tree, RepositoryFolder)
    assert tree.children[0].size == 1536


def test_scan_folder_tree_records_dependency_size(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    (repo / "src").mkdir()
    (repo / "src" / "main.py").write_bytes(b"x" * 100)
    (repo / "node_modules" / "pkg").mkdir(parents=True)
    (repo / "node_modules" / "pkg" / "index.js").write_bytes(b"x" * 1024)
    (repo / "vendor" / "lib").mkdir(parents=True)
    (repo / "vendor" / "lib" / "lib.bin").write_bytes(b"x" * 2048)
    (repo / "empty").mkdir()

    tree = scan_folder_tree(tmp_path)

    assert isinstance(tree, RepositoryFolder)
    repository = tree.children[0]
    assert repository.deps_size == 3072
    assert repository.size == 3172


def test_scan_folder_tree_records_dart_dependency_size(tmp_path: Path) -> None:
    repo = tmp_path / "dart_repo"
    (repo / ".git").mkdir(parents=True)
    (repo / "lib").mkdir()
    (repo / "lib" / "main.dart").write_bytes(b"x" * 100)
    (repo / ".dart_tool" / "build").mkdir(parents=True)
    (repo / ".dart_tool" / "build" / "cache.bin").write_bytes(b"x" * 1024)
    (repo / ".pub-cache" / "hosted").mkdir(parents=True)
    (repo / ".pub-cache" / "hosted" / "pkg.bin").write_bytes(b"x" * 512)
    (repo / ".pub").mkdir()
    (repo / ".pub" / "state.bin").write_bytes(b"x" * 256)

    tree = scan_folder_tree(tmp_path)

    assert isinstance(tree, RepositoryFolder)
    repository = tree.children[0]
    assert repository.deps_size == 1792
    assert repository.size == 1892


def test_directory_size_handles_long_paths(tmp_path: Path) -> None:
    current = windows_long_path(tmp_path)
    for _ in range(10):
        current = os.path.join(current, "a" * 30)
        os.mkdir(current)
    deep_file = os.path.join(current, "payload.bin")
    with open(deep_file, "wb") as handle:
        handle.write(b"x" * 128)

    assert directory_size(tmp_path) == 128


@pytest.mark.skipif(os.name != "nt", reason="Windows extended-length path formatting")
def test_windows_long_path_formatting() -> None:
    assert windows_long_path(r"C:\foo\bar") == r"\\?\C:\foo\bar"
    assert windows_long_path(r"\\server\share\dir") == r"\\?\UNC\server\share\dir"
    assert windows_long_path(r"\\?\C:\foo") == r"\\?\C:\foo"
