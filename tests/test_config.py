from pathlib import Path

from repomaid.config import Config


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
