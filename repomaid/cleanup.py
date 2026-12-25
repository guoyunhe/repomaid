from __future__ import annotations

import os
import shutil
import stat
import sys
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from repomaid.git import get_repository_status
from repomaid.i18n import _
from repomaid.repositories import (
    Repository,
    dependency_directories,
    format_size,
    windows_long_path,
)
from repomaid.trash import move_to_trash

SECONDS_PER_DAY = 24 * 60 * 60

CleanupProgress = Callable[[int, int], None]


class CleanupStatus(StrEnum):
    NONE = "none"
    WARNING = "warning"
    ERROR = "error"


def classify_modified_at(
    modified_at: datetime,
    *,
    dependency_days: int,
    repository_days: int,
    now: datetime | None = None,
) -> CleanupStatus:
    _validate_days(dependency_days, repository_days)
    current_time = now if now is not None else datetime.now().astimezone()
    age_seconds = current_time.timestamp() - modified_at.timestamp()
    if age_seconds >= repository_days * SECONDS_PER_DAY:
        return CleanupStatus.ERROR
    if age_seconds >= dependency_days * SECONDS_PER_DAY:
        return CleanupStatus.WARNING
    return CleanupStatus.NONE


@dataclass(frozen=True)
class CleanupPlan:
    clean_dependencies: tuple[Repository, ...] = ()
    clean_repositories: tuple[Repository, ...] = ()

    @property
    def dependency_freed_bytes(self) -> int:
        return sum(repository.deps_size for repository in self.clean_dependencies)

    @property
    def repository_freed_bytes(self) -> int:
        return sum(repository.size for repository in self.clean_repositories)

    @property
    def freed_bytes(self) -> int:
        return self.dependency_freed_bytes + self.repository_freed_bytes

    @property
    def estimated_freed_bytes(self) -> int:
        return self.freed_bytes

    @property
    def has_work(self) -> bool:
        return bool(self.clean_dependencies or self.clean_repositories)


@dataclass(frozen=True)
class CleanupResult:
    cleaned_dependencies: tuple[Repository, ...] = ()
    cleaned_repositories: tuple[Repository, ...] = ()
    errors: tuple[str, ...] = ()

    @property
    def changed(self) -> bool:
        return bool(self.cleaned_dependencies or self.cleaned_repositories)


def _validate_days(dependency_days: int, repository_days: int) -> None:
    if dependency_days < 0:
        raise ValueError("Dependency cleanup days cannot be negative")
    if repository_days <= dependency_days:
        raise ValueError("Repository cleanup days must be longer than dependency cleanup days")


def plan_cleanup(
    repositories: list[Repository] | tuple[Repository, ...],
    *,
    dependency_days: int,
    repository_days: int,
    now: datetime | None = None,
) -> CleanupPlan:
    _validate_days(dependency_days, repository_days)
    current_time = now if now is not None else datetime.now().astimezone()
    current_timestamp = current_time.timestamp()
    dependency_seconds = dependency_days * SECONDS_PER_DAY
    repository_seconds = repository_days * SECONDS_PER_DAY

    clean_dependencies: list[Repository] = []
    clean_repositories: list[Repository] = []
    for repository in repositories:
        if repository.protected:
            continue
        age_seconds = current_timestamp - repository.modified_at.timestamp()
        if age_seconds >= repository_seconds:
            clean_repositories.append(repository)
        elif age_seconds >= dependency_seconds and repository.deps_size > 0:
            clean_dependencies.append(repository)
    return CleanupPlan(tuple(clean_dependencies), tuple(clean_repositories))


def _handle_remove_readonly(
    func: Callable[[str], object],
    path: str,
    exc: BaseException,
) -> None:
    if not isinstance(exc, PermissionError):
        raise exc
    try:
        if not os.path.islink(path):
            os.chmod(path, stat.S_IRWXU)
        if os.name != "nt":
            parent = os.path.dirname(path)
            if parent and parent != path:
                parent_mode = os.stat(parent).st_mode
                os.chmod(parent, parent_mode | stat.S_IWUSR | stat.S_IXUSR)
    except OSError:
        raise exc from None
    func(path)


def _remove_tree(directory: Path) -> None:
    target = windows_long_path(directory)
    if sys.version_info >= (3, 12):
        shutil.rmtree(target, onexc=_handle_remove_readonly)
    else:
        shutil.rmtree(
            target,
            onerror=lambda func, path, exc_info: _handle_remove_readonly(func, path, exc_info[1]),
        )


def clean_dependencies(repository: Repository) -> tuple[Path, ...]:
    removed: list[Path] = []
    for directory in dependency_directories(repository.path):
        _remove_tree(directory)
        removed.append(directory)
    return tuple(removed)


def move_repository_to_trash(repository: Repository) -> Path | None:
    return move_to_trash(repository.path)


def clean_repository(repository: Repository) -> None:
    move_repository_to_trash(repository)


def execute_cleanup(
    plan: CleanupPlan,
    *,
    progress: CleanupProgress | None = None,
) -> CleanupResult:
    cleaned_dependencies: list[Repository] = []
    cleaned_repositories: list[Repository] = []
    errors: list[str] = []
    total = len(plan.clean_repositories) + len(plan.clean_dependencies)
    completed = 0
    if progress is not None:
        progress(completed, total)

    for repository in plan.clean_repositories:
        try:
            clean_repository(repository)
        except OSError as error:
            errors.append(f"{repository.path}: {error}")
        else:
            cleaned_repositories.append(repository)
        completed += 1
        if progress is not None:
            progress(completed, total)

    for repository in plan.clean_dependencies:
        try:
            removed = clean_dependencies(repository)
        except OSError as error:
            errors.append(f"{repository.path}: {error}")
        else:
            if removed:
                cleaned_dependencies.append(repository)
        completed += 1
        if progress is not None:
            progress(completed, total)

    return CleanupResult(
        tuple(cleaned_dependencies),
        tuple(cleaned_repositories),
        tuple(errors),
    )


def run_cleanup(
    repositories: list[Repository] | tuple[Repository, ...],
    *,
    dependency_days: int,
    repository_days: int,
    now: datetime | None = None,
    verify_status: bool = True,
    progress: CleanupProgress | None = None,
) -> CleanupResult:
    checked_repositories: list[Repository] = []
    for repository in repositories:
        if repository.protected or not verify_status:
            checked_repositories.append(repository)
            continue
        status = get_repository_status(repository.path)
        if status.protected:
            checked_repositories.append(
                replace(
                    repository,
                    uncommitted=status.uncommitted,
                    unpushed=status.unpushed,
                )
            )
        else:
            checked_repositories.append(repository)

    plan = plan_cleanup(
        checked_repositories,
        dependency_days=dependency_days,
        repository_days=repository_days,
        now=now,
    )
    return execute_cleanup(plan, progress=progress)


def format_cleanup_plan(plan: CleanupPlan, *, include_estimate: bool = True) -> str:
    lines = (
        [_("Estimated space to free: {size}").format(size=format_size(plan.freed_bytes))]
        if include_estimate
        else []
    )

    cleanup_repositories = sorted(plan.clean_repositories, key=lambda repo: str(repo.path))
    if cleanup_repositories:
        lines.append("")
        lines.append(_("Repositories to delete ({count}):").format(count=len(cleanup_repositories)))
        for repository in cleanup_repositories:
            lines.append(f"  - {repository.path} ({format_size(repository.size)})")

    dependency_repositories = sorted(plan.clean_dependencies, key=lambda repo: str(repo.path))
    if dependency_repositories:
        lines.append("")
        lines.append(
            _("Dependencies to clean ({count}):").format(count=len(dependency_repositories))
        )
        for repository in dependency_repositories:
            directories = dependency_directories(repository.path)
            directory_names = ", ".join(directory.name for directory in directories)
            suffix = f" [{directory_names}]" if directory_names else ""
            lines.append(f"  - {repository.path} ({format_size(repository.deps_size)}){suffix}")

    return "\n".join(lines)
