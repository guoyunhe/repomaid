from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QFile

from repomaid.trash import move_to_trash


def test_move_to_trash_missing_path_raises(tmp_path: Path) -> None:
    missing = tmp_path / "does-not-exist"
    with pytest.raises(FileNotFoundError):
        move_to_trash(missing)


def test_move_to_trash_returns_destination_path(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "repo"
    source.mkdir()
    trashed = tmp_path / "trash" / "repo"
    called: list[str] = []

    def fake_move_to_trash(file_name: str) -> tuple[bool, str]:
        called.append(file_name)
        return True, str(trashed)

    monkeypatch.setattr(QFile, "moveToTrash", staticmethod(fake_move_to_trash))

    result = move_to_trash(source)

    assert called == [str(source.resolve())]
    assert result == trashed


def test_move_to_trash_returns_none_when_qt_omits_path(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "repo"
    source.mkdir()

    monkeypatch.setattr(QFile, "moveToTrash", staticmethod(lambda _name: (True, "")))

    assert move_to_trash(source) is None


def test_move_to_trash_raises_oserror_on_failure(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "repo"
    source.mkdir()

    monkeypatch.setattr(QFile, "moveToTrash", staticmethod(lambda _name: (False, "")))

    with pytest.raises(OSError, match="Failed to move path to trash"):
        move_to_trash(source)


def test_move_to_trash_accepts_plain_bool_true(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "repo"
    source.mkdir()

    monkeypatch.setattr(QFile, "moveToTrash", staticmethod(lambda _name: True))

    assert move_to_trash(source) is None


def test_move_to_trash_raises_oserror_on_plain_bool_false(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "repo"
    source.mkdir()

    monkeypatch.setattr(QFile, "moveToTrash", staticmethod(lambda _name: False))

    with pytest.raises(OSError, match="Failed to move path to trash"):
        move_to_trash(source)
