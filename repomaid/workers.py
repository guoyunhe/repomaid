from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Signal

from repomaid import cleanup, languages, repositories
from repomaid.cache import Cache, CacheEntry, repository_signature
from repomaid.cleanup import CleanupPlan, CleanupResult
from repomaid.git import get_repository_status
from repomaid.repositories import (
    Repository,
    RepositoryFolder,
    RepositoryNode,
    scan_folder_tree,
)


def apply_cached_metadata(node: RepositoryNode, cache: Cache) -> RepositoryNode:
    if isinstance(node, Repository):
        cached = cache.lookup(node.path)
        if cached is None:
            return node
        return replace(
            node,
            size=cached.size,
            deps_size=cached.deps_size,
            language=cached.language,
        )
    return RepositoryFolder(
        node.path,
        tuple(apply_cached_metadata(child, cache) for child in node.children),
    )


class SizeSignals(QObject):
    size_ready = Signal(int, str, int, int, int, int, int, str, str)


class SizeWorker(QRunnable):
    def __init__(
        self,
        signals: SizeSignals,
        generation: int,
        path: Path,
        *,
        cached: CacheEntry | None = None,
    ) -> None:
        super().__init__()
        self.setAutoDelete(True)
        self._signals = signals
        self._generation = generation
        self._path = path
        self._cached = cached

    def run(self) -> None:
        signature = repository_signature(self._path)
        cached = self._cached
        if cached is not None and cached.signature and cached.signature == signature:
            size = cached.size
            deps_size = cached.deps_size
            language = cached.language
            from_cache = 1
        else:
            size = repositories.directory_size(self._path)
            deps_size = repositories.dependencies_size(self._path)
            language = languages.detect_main_language(self._path)
            from_cache = 0
        status = get_repository_status(self._path)
        self._signals.size_ready.emit(
            self._generation,
            str(self._path),
            size,
            deps_size,
            int(status.uncommitted),
            int(status.unpushed),
            from_cache,
            language,
            signature,
        )


class ScanSignals(QObject):
    scan_progress = Signal(int, int, int)
    scan_ready = Signal(int, object)


class ScanWorker(QRunnable):
    def __init__(
        self,
        signals: ScanSignals,
        generation: int,
        folders: list[Path],
        cache: Cache,
        *,
        scan: Callable[..., RepositoryNode] = scan_folder_tree,
    ) -> None:
        super().__init__()
        self.setAutoDelete(True)
        self._signals = signals
        self._generation = generation
        self._folders = folders
        self._cache = cache
        self._scan = scan

    def run(self) -> None:
        nodes: list[RepositoryNode] = []
        total = len(self._folders)
        if total > 0:
            self._signals.scan_progress.emit(self._generation, 0, total)
        for completed, folder in enumerate(self._folders, start=1):
            try:
                node = self._scan(folder, include_size=False)
            except OSError:
                pass
            else:
                nodes.append(apply_cached_metadata(node, self._cache))
            self._signals.scan_progress.emit(self._generation, completed, total)
        self._signals.scan_ready.emit(self._generation, nodes)


class CleanupSignals(QObject):
    progress = Signal(int, int, int)
    finished = Signal(int, object)


class CleanupWorker(QRunnable):
    def __init__(
        self,
        signals: CleanupSignals,
        generation: int,
        plan: CleanupPlan,
        *,
        execute: Callable[..., CleanupResult] | None = None,
    ) -> None:
        super().__init__()
        self.setAutoDelete(True)
        self._signals = signals
        self._generation = generation
        self._plan = plan
        self._execute = execute

    def run(self) -> None:
        def report(completed: int, total: int) -> None:
            self._signals.progress.emit(self._generation, completed, total)

        execute = self._execute or cleanup.execute_cleanup
        try:
            result = execute(self._plan, progress=report)
        except Exception as error:
            result = CleanupResult(errors=(str(error),))
        self._signals.finished.emit(self._generation, result)
