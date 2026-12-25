from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class GitStatus:
    uncommitted: bool = False
    unpushed: bool = False

    @property
    def protected(self) -> bool:
        return self.uncommitted or self.unpushed


def _run_git(repository: Path, arguments: list[str]) -> subprocess.CompletedProcess[str] | None:
    environment = os.environ.copy()
    environment.setdefault("GIT_OPTIONAL_LOCKS", "0")
    environment.setdefault("LC_ALL", "C")
    kwargs: dict[str, Any] = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": 10,
        "env": environment,
        "check": False,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        return subprocess.run(
            ["git", "-C", str(repository), *arguments],
            **kwargs,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def get_repository_status(repository: Path) -> GitStatus:
    """Inspect a Git repository for uncommitted changes and unpushed local commits."""
    status_result = _run_git(repository, ["status", "--porcelain"])
    if status_result is None or status_result.returncode != 0:
        return GitStatus()

    uncommitted = bool(status_result.stdout.strip())

    ahead_result = _run_git(repository, ["rev-list", "--count", "@{upstream}..HEAD"])
    if ahead_result is not None and ahead_result.returncode == 0:
        try:
            unpushed = int(ahead_result.stdout.strip()) > 0
        except ValueError:
            unpushed = False
    else:
        head_result = _run_git(repository, ["rev-parse", "--verify", "HEAD"])
        unpushed = head_result is not None and head_result.returncode == 0

    return GitStatus(uncommitted, unpushed)
