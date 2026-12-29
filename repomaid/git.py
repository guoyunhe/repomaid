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


def _run_git(
    repository: Path,
    arguments: list[str],
    *,
    input_text: str | None = None,
) -> subprocess.CompletedProcess[str] | None:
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
        "input": input_text,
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


_TRUTHY_ATTR_VALUES = frozenset({"set", "true"})
_FALSY_ATTR_VALUES = frozenset({"unset", "false"})
_EXCLUDED_LINGUIST_ATTRS = (
    "linguist-vendored",
    "vendored",
    "linguist-generated",
    "linguist-documentation",
)
_LANGUAGE_DETECTION_ATTRS = (*_EXCLUDED_LINGUIST_ATTRS, "linguist-detectable")


def list_unignored_files(repository: Path) -> list[str] | None:
    """List tracked and non-ignored untracked files relative to repository root.

    Returns None when the path is not a Git repository or Git cannot be run.
    """
    result = _run_git(
        repository,
        ["ls-files", "-z", "--cached", "--others", "--exclude-standard"],
    )
    if result is None or result.returncode != 0:
        return None
    return [entry for entry in result.stdout.split("\0") if entry]


def filter_gitattributes_excluded(repository: Path, rel_paths: list[str]) -> list[str]:
    """Exclude files marked as vendored, generated, documentation, or non-detectable."""
    if not rel_paths:
        return []
    result = _run_git(
        repository,
        ["check-attr", "--stdin", "-z", *_LANGUAGE_DETECTION_ATTRS],
        input_text="".join(f"{path}\0" for path in rel_paths),
    )
    if result is None or result.returncode != 0:
        return rel_paths

    tokens = result.stdout.split("\0")
    attrs_by_path: dict[str, dict[str, str]] = {}
    for index in range(0, len(tokens) - 2, 3):
        path, attr, value = tokens[index], tokens[index + 1], tokens[index + 2].lower()
        attrs_by_path.setdefault(path, {})[attr] = value

    kept: list[str] = []
    for path in rel_paths:
        attrs = attrs_by_path.get(path, {})
        detectable = attrs.get("linguist-detectable")
        if detectable in _TRUTHY_ATTR_VALUES:
            kept.append(path)
            continue
        if detectable in _FALSY_ATTR_VALUES:
            continue
        if any(attrs.get(attr) in _TRUTHY_ATTR_VALUES for attr in _EXCLUDED_LINGUIST_ATTRS):
            continue
        kept.append(path)
    return kept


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
