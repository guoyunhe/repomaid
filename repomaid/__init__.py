"""Repo Maid — a digital maid that keeps local Git repositories spotless."""

from importlib.metadata import PackageNotFoundError, version

APP_ID = "me.guoyunhe.repomaid"
APP_NAME = "Repo Maid"
APP_DESCRIPTION = "Keep local Git repositories spotless by sweeping away stale projects."

try:
    __version__ = version("repo-maid")
except PackageNotFoundError:  # pragma: no cover - running from a source checkout
    __version__ = "0.0.0"

__all__ = ["APP_DESCRIPTION", "APP_ID", "APP_NAME", "__version__"]
