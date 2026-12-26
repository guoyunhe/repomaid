import sys
from pathlib import Path

import pytest

from repomaid import APP_ID
from repomaid.cache import default_cache_path
from repomaid.config import Config, default_config_path


def test_config_persists_folders_across_loads(tmp_path: Path) -> None:
    config_path = tmp_path / "config" / "config.json"
    folder = tmp_path / "projects"
    folder.mkdir()
    other = tmp_path / "other"
    other.mkdir()

    config = Config(config_path)
    assert config.add_folder(folder)
    assert not config.add_folder(folder)
    assert config.add_folder(other)
    assert config.save()

    loaded = Config(config_path)
    assert loaded.folders == (folder.resolve(), other.resolve())

    assert loaded.remove_folder(folder)
    assert not loaded.remove_folder(folder)
    assert loaded.save()
    assert Config(config_path).folders == (other.resolve(),)


def test_config_ignores_invalid_file(tmp_path: Path) -> None:
    config_path = tmp_path / "config.json"
    config_path.write_text("{not json", encoding="utf-8")

    assert Config(config_path).folders == ()


def test_config_persists_cleanup_days_and_validates_order(tmp_path: Path) -> None:
    config_path = tmp_path / "config.json"
    config = Config(config_path)
    assert config.dependency_cleanup_days < config.repository_cleanup_days

    config.set_cleanup_days(7, 30)
    assert config.save()

    loaded = Config(config_path)
    assert loaded.dependency_cleanup_days == 7
    assert loaded.repository_cleanup_days == 30

    with pytest.raises(ValueError):
        config.set_cleanup_days(30, 30)
    with pytest.raises(ValueError):
        config.set_cleanup_days(30, 21)
    with pytest.raises(ValueError):
        config.set_cleanup_days(-1, 30)


def test_cache_file_lives_next_to_config(tmp_path: Path) -> None:
    config = Config(tmp_path / "config.json")

    assert config.cache_path == tmp_path / "cache.json"


def test_macos_uses_library_directories_for_config_and_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(Path, "home", classmethod(lambda _cls: tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg-config"))

    expected_config = tmp_path / "Library" / "Application Support" / APP_ID / "config.json"
    expected_cache = tmp_path / "Library" / "Caches" / APP_ID / "cache.json"

    assert default_config_path() == expected_config
    assert Config().cache_path == expected_cache
    assert default_cache_path(expected_config) == expected_cache
    assert default_cache_path(tmp_path / "custom.json") == tmp_path / "cache.json"
