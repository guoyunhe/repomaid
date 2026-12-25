from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from repomaid.git import GitStatus, get_repository_status
from repomaid.git import _run_git as run_git_helper


def _run_git(repository: Path, *arguments: str) -> None:
    subprocess.run(
        ["git", "-C", str(repository), *arguments],
        check=True,
        capture_output=True,
        text=True,
    )


def _init_repository(path: Path) -> None:
    path.mkdir(parents=True)
    _run_git(path, "init")
    _run_git(path, "config", "user.email", "test@example.com")
    _run_git(path, "config", "user.name", "Test User")


def test_repository_status_detects_uncommitted_and_unpushed(tmp_path: Path) -> None:
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", str(remote)], check=True, capture_output=True)
    local = tmp_path / "local"
    subprocess.run(["git", "clone", str(remote), str(local)], check=True, capture_output=True)
    _run_git(local, "config", "user.email", "test@example.com")
    _run_git(local, "config", "user.name", "Test User")
    (local / "tracked.txt").write_text("initial\n", encoding="utf-8")
    _run_git(local, "add", "tracked.txt")
    _run_git(local, "commit", "-m", "initial")
    _run_git(local, "push", "-u", "origin", "HEAD")

    assert get_repository_status(local) == GitStatus(False, False)

    (local / "tracked.txt").write_text("changed\n", encoding="utf-8")
    assert get_repository_status(local) == GitStatus(True, False)

    _run_git(local, "add", "tracked.txt")
    _run_git(local, "commit", "-m", "local change")
    assert get_repository_status(local) == GitStatus(False, True)


def test_repository_status_marks_commits_without_remote_as_unpushed(tmp_path: Path) -> None:
    repository = tmp_path / "local-only"
    _init_repository(repository)
    (repository / "file.txt").write_text("content\n", encoding="utf-8")
    _run_git(repository, "add", "file.txt")
    _run_git(repository, "commit", "-m", "initial")

    assert get_repository_status(repository) == GitStatus(False, True)

    (repository / "untracked.txt").write_text("untracked\n", encoding="utf-8")
    assert get_repository_status(repository) == GitStatus(True, True)


def test_run_git_uses_utf8_and_suppresses_console_on_windows(tmp_path: Path, monkeypatch) -> None:
    captured_kwargs: list[dict[str, object]] = []

    def fake_run(command, **kwargs):
        captured_kwargs.append(kwargs)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False)

    monkeypatch.setattr(sys, "platform", "win32")
    assert run_git_helper(tmp_path, ["status"]) is not None
    assert captured_kwargs[-1]["encoding"] == "utf-8"
    assert captured_kwargs[-1]["errors"] == "replace"
    assert captured_kwargs[-1]["creationflags"] == subprocess.CREATE_NO_WINDOW

    monkeypatch.setattr(sys, "platform", "linux")
    assert run_git_helper(tmp_path, ["status"]) is not None
    assert captured_kwargs[-1]["encoding"] == "utf-8"
    assert captured_kwargs[-1]["errors"] == "replace"
    assert "creationflags" not in captured_kwargs[-1]


def test_repository_status_handles_non_ascii_filename_with_quotepath_false(
    tmp_path: Path,
) -> None:
    repository = tmp_path / "unicode-repo"
    _init_repository(repository)
    _run_git(repository, "config", "core.quotepath", "false")
    (repository / "測試檔案.txt").write_text("內容\n", encoding="utf-8")

    assert get_repository_status(repository) == GitStatus(True, False)
