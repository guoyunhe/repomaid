from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from repomaid.cleanup import execute_cleanup, plan_cleanup, run_cleanup
from repomaid.repositories import Repository


def _make_repository(path: Path) -> None:
    (path / ".git").mkdir(parents=True)
    (path / "src").mkdir()
    (path / "src" / "main.py").write_text("print('hello')\n", encoding="utf-8")


def test_plan_cleanup_uses_dependency_and_repository_thresholds() -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    repositories = [
        Repository(Path("/repos/old-deps"), now - timedelta(days=10), deps_size=1024),
        Repository(Path("/repos/old-repo"), now - timedelta(days=100)),
        Repository(Path("/repos/fresh"), now - timedelta(days=1)),
    ]

    plan = plan_cleanup(
        repositories,
        dependency_days=5,
        repository_days=30,
        now=now,
    )

    assert [repository.name for repository in plan.clean_dependencies] == ["old-deps"]
    assert [repository.name for repository in plan.clean_repositories] == ["old-repo"]


def test_plan_cleanup_skips_dependency_cleanup_without_dependencies() -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    repositories = [
        Repository(Path("/repos/old-deps"), now - timedelta(days=10), deps_size=0),
        Repository(Path("/repos/old-deps-with-size"), now - timedelta(days=10), deps_size=1),
    ]

    plan = plan_cleanup(
        repositories,
        dependency_days=5,
        repository_days=30,
        now=now,
    )

    assert [repository.name for repository in plan.clean_dependencies] == ["old-deps-with-size"]


def test_plan_cleanup_requires_longer_repository_threshold() -> None:
    with pytest.raises(ValueError):
        plan_cleanup([], dependency_days=30, repository_days=30)
    with pytest.raises(ValueError):
        plan_cleanup([], dependency_days=31, repository_days=30)
    with pytest.raises(ValueError):
        plan_cleanup([], dependency_days=-1, repository_days=30)


def test_run_cleanup_removes_dependencies_or_whole_repository(tmp_path: Path) -> None:
    now = datetime.now(UTC)
    old_deps = tmp_path / "old-deps"
    _make_repository(old_deps)
    (old_deps / "node_modules" / "pkg").mkdir(parents=True)
    (old_deps / "node_modules" / "pkg" / "index.js").write_text("module\n", encoding="utf-8")
    (old_deps / "vendor" / "lib").mkdir(parents=True)
    (old_deps / "vendor" / "lib" / "lib.bin").write_bytes(b"x" * 16)

    old_repo = tmp_path / "old-repo"
    _make_repository(old_repo)

    fresh = tmp_path / "fresh"
    _make_repository(fresh)
    (fresh / "node_modules").mkdir()
    (fresh / "node_modules" / "index.js").write_text("module\n", encoding="utf-8")

    for path, age_days in ((old_deps, 10), (old_repo, 40), (fresh, 1)):
        timestamp = (now - timedelta(days=age_days)).timestamp()
        os.utime(path / ".git", (timestamp, timestamp))

    repositories = [
        Repository(old_deps, now - timedelta(days=10), deps_size=16),
        Repository(old_repo, now - timedelta(days=40)),
        Repository(fresh, now - timedelta(days=1)),
    ]

    result = run_cleanup(
        repositories,
        dependency_days=5,
        repository_days=30,
        now=now,
    )

    assert [repository.name for repository in result.cleaned_dependencies] == ["old-deps"]
    assert [repository.name for repository in result.cleaned_repositories] == ["old-repo"]
    assert not result.errors
    assert not (old_deps / "node_modules").exists()
    assert not (old_deps / "vendor").exists()
    assert (old_deps / "src" / "main.py").exists()
    assert not old_repo.exists()
    assert (fresh / "node_modules" / "index.js").exists()


def test_execute_cleanup_reports_progress(tmp_path: Path) -> None:
    now = datetime.now(UTC)
    old_deps = tmp_path / "old-deps"
    _make_repository(old_deps)
    (old_deps / "node_modules").mkdir()
    old_repo = tmp_path / "old-repo"
    _make_repository(old_repo)

    plan = plan_cleanup(
        [
            Repository(old_deps, now - timedelta(days=10), deps_size=16),
            Repository(old_repo, now - timedelta(days=40), size=32),
        ],
        dependency_days=5,
        repository_days=30,
        now=now,
    )
    events: list[tuple[int, int]] = []

    result = execute_cleanup(
        plan, progress=lambda completed, total: events.append((completed, total))
    )

    assert [repository.name for repository in result.cleaned_repositories] == ["old-repo"]
    assert [repository.name for repository in result.cleaned_dependencies] == ["old-deps"]
    assert events == [(0, 2), (1, 2), (2, 2)]


def test_plan_cleanup_skips_protected_repositories() -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    repositories = [
        Repository(
            Path("/repos/uncommitted"),
            now - timedelta(days=100),
            uncommitted=True,
        ),
        Repository(
            Path("/repos/unpushed"),
            now - timedelta(days=100),
            unpushed=True,
        ),
    ]

    plan = plan_cleanup(
        repositories,
        dependency_days=5,
        repository_days=30,
        now=now,
    )

    assert not plan.clean_dependencies
    assert not plan.clean_repositories
