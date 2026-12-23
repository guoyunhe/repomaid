from pathlib import Path

import pytest

from repomaid.repositories import RepositoryFolder, find_repositories, scan_folder_tree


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
