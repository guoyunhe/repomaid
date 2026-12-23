from pathlib import Path

from repomaid.cache import SizeCache, default_cache_path, repository_signature


def test_size_cache_roundtrip_and_signature_validation(tmp_path: Path) -> None:
    repository = tmp_path / "repo"
    (repository / ".git").mkdir(parents=True)
    (repository / "data.bin").write_bytes(b"x" * 100)

    cache_path = tmp_path / "config.sizes.json"
    assert default_cache_path(tmp_path / "config.json") == cache_path

    cache = SizeCache(cache_path)
    cache.put(repository, 100, 20, language="Python")
    assert cache.save()

    loaded = SizeCache(cache_path)
    entry = loaded.get(repository)
    assert entry is not None
    assert entry.size == 100
    assert entry.deps_size == 20
    assert entry.language == "Python"
    assert entry.signature == repository_signature(repository)

    (repository / "data.bin").write_bytes(b"x" * 200)
    assert loaded.get(repository) is None

    loaded.remove(repository)
    assert loaded.save()
    assert len(SizeCache(cache_path)) == 0


def test_size_cache_ignores_invalid_file(tmp_path: Path) -> None:
    cache_path = tmp_path / "sizes.json"
    cache_path.write_text("not json", encoding="utf-8")

    assert len(SizeCache(cache_path)) == 0
