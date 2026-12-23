from datetime import datetime
from pathlib import Path

from repomaid.cache import Cache, default_cache_path, repository_signature
from repomaid.repositories import Repository, RepositoryFolder


def test_cache_roundtrip_and_signature_validation(tmp_path: Path) -> None:
    repository = tmp_path / "repo"
    (repository / ".git").mkdir(parents=True)
    (repository / "data.bin").write_bytes(b"x" * 100)

    cache_path = tmp_path / "cache.json"
    assert default_cache_path(tmp_path / "config.json") == cache_path

    cache = Cache(cache_path)
    cache.put(repository, 100, 20, language="Python")
    repository_node = Repository(
        repository,
        datetime.now().astimezone(),
        size=100,
        deps_size=20,
        language="Python",
    )
    assert cache.save([RepositoryFolder(tmp_path, (repository_node,))])

    loaded = Cache(cache_path)
    assert len(loaded) == 1
    entry = loaded.lookup(repository)
    assert entry is not None
    assert entry.size == 100
    assert entry.deps_size == 20
    assert entry.language == "Python"
    assert entry.signature == repository_signature(repository)
    assert loaded.get(repository) == entry

    (repository / "data.bin").write_bytes(b"x" * 200)
    assert loaded.get(repository) is None

    loaded.remove(repository)
    assert len(loaded) == 0


def test_cache_ignores_invalid_file(tmp_path: Path) -> None:
    cache_path = tmp_path / "cache.json"
    cache_path.write_text("not json", encoding="utf-8")

    assert len(Cache(cache_path)) == 0


def test_cache_roundtrips_folder_and_repository_tree(tmp_path: Path) -> None:
    now = datetime.now().astimezone()
    repository = Repository(
        tmp_path / "projects" / "group" / "repo",
        now,
        size=1024,
        deps_size=512,
        uncommitted=True,
        unpushed=False,
        language="Python",
    )
    group = RepositoryFolder(tmp_path / "projects" / "group", (repository,))
    root = RepositoryFolder(tmp_path / "projects", (group,))

    cache_path = tmp_path / "cache.json"
    cache = Cache(cache_path)
    assert cache.save([root])

    loaded = Cache(cache_path)
    assert len(loaded.nodes) == 1
    loaded_root = loaded.nodes[0]
    assert isinstance(loaded_root, RepositoryFolder)
    assert loaded_root.path == root.path
    loaded_group = loaded_root.children[0]
    assert isinstance(loaded_group, RepositoryFolder)
    loaded_repository = loaded_group.children[0]
    assert isinstance(loaded_repository, Repository)
    assert loaded_repository.path == repository.path
    assert loaded_repository.size == 1024
    assert loaded_repository.deps_size == 512
    assert loaded_repository.uncommitted is True
    assert loaded_repository.unpushed is False
    assert loaded_repository.language == "Python"
    assert loaded_repository.modified_at == now
    assert len(loaded) == 1
