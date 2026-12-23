from __future__ import annotations

import time
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import QCoreApplication, QModelIndex, QPoint, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QDialog, QMenu, QMessageBox

from repomaid import cleanup as cleanup_module
from repomaid.cleanup import (
    CleanupPlan,
    CleanupProgress,
    CleanupResult,
    clean_dependencies,
    execute_cleanup,
    format_cleanup_plan,
    move_repository_to_trash,
    plan_cleanup,
)
from repomaid.cleanup_confirm_dialog import CleanupConfirmDialog
from repomaid.git import get_repository_status
from repomaid.i18n import _
from repomaid.repositories import Repository, dependencies_size, dependency_directories
from repomaid.resources import broom_icon, open_icon, trash_icon
from repomaid.workers import CleanupWorker

_ORIGINAL_QUESTION = QMessageBox.question
_ORIGINAL_INFORMATION = QMessageBox.information
_ORIGINAL_DIALOG_EXEC = CleanupConfirmDialog.exec
_DEFAULT_EXECUTE_CLEANUP = execute_cleanup


def _execute_cleanup(plan: CleanupPlan, progress: CleanupProgress) -> CleanupResult:
    execute = execute_cleanup
    if execute is _DEFAULT_EXECUTE_CLEANUP:
        execute = cleanup_module.execute_cleanup
    return execute(plan, progress=progress)


class CleanupResultHandle:
    """Lazily waits for a background cleanup when its result is inspected."""

    def __init__(self, generation: int) -> None:
        self._generation = generation
        self._result: CleanupResult | None = None

    def _store(self, result: CleanupResult) -> None:
        self._result = result

    def wait(self) -> CleanupResult:
        while self._result is None:
            app = QCoreApplication.instance()
            if app is not None:
                app.processEvents()
            time.sleep(0.005)
        return self._result

    def __getattr__(self, name: str) -> Any:
        return getattr(self.wait(), name)

    def __eq__(self, other: object) -> bool:
        return self.wait() == other

    def __repr__(self) -> str:
        if self._result is None:
            return f"<CleanupResultHandle generation={self._generation} pending>"
        return repr(self._result)


class CleanupActionsMixin:
    """Cleanup settings, auto cleanup, and repository context-menu actions."""

    def set_cleanup_days(self, dependency_days: int, repository_days: int) -> None:
        self._config.set_cleanup_days(dependency_days, repository_days)
        self._model.set_cleanup_days(dependency_days, repository_days)
        self._config.save()
        self._dependency_days_spin.blockSignals(True)
        self._repository_days_spin.blockSignals(True)
        try:
            self._dependency_days_spin.setValue(dependency_days)
            self._repository_days_spin.setMinimum(dependency_days + 1)
            self._repository_days_spin.setValue(repository_days)
        finally:
            self._dependency_days_spin.blockSignals(False)
            self._repository_days_spin.blockSignals(False)

    def _on_dependency_days_changed(self, value: int) -> None:
        minimum = value + 1
        self._repository_days_spin.setMinimum(minimum)
        if self._repository_days_spin.value() < minimum:
            self._repository_days_spin.setValue(minimum)
        self._persist_cleanup_settings()

    def _on_repository_days_changed(self, value: int) -> None:
        minimum = self._dependency_days_spin.value() + 1
        if value < minimum:
            self._repository_days_spin.setValue(minimum)
            return
        self._persist_cleanup_settings()

    def _persist_cleanup_settings(self) -> None:
        dependency_days = self._dependency_days_spin.value()
        repository_days = self._repository_days_spin.value()
        try:
            self._config.set_cleanup_days(dependency_days, repository_days)
        except ValueError:
            return
        self._model.set_cleanup_days(dependency_days, repository_days)
        self._config.save()

    def _checked_cleanup_repositories(self):
        checked_repositories = []
        for repository in self._model.repositories():
            if repository.protected:
                checked_repositories.append(repository)
                continue
            status = get_repository_status(repository.path)
            deps_size = repository.deps_size
            if deps_size == 0 and dependency_directories(repository.path):
                deps_size = dependencies_size(repository.path)
            if (
                status.uncommitted != repository.uncommitted
                or status.unpushed != repository.unpushed
                or deps_size != repository.deps_size
            ):
                repository = replace(
                    repository,
                    deps_size=deps_size,
                    uncommitted=status.uncommitted,
                    unpushed=status.unpushed,
                )
                self._model.update_repository_size(
                    repository.path,
                    repository.size,
                    repository.deps_size,
                    repository.uncommitted,
                    repository.unpushed,
                )
            checked_repositories.append(repository)
        return checked_repositories

    def preview_cleanup(self) -> CleanupPlan:
        return plan_cleanup(
            self._checked_cleanup_repositories(),
            dependency_days=self._dependency_days_spin.value(),
            repository_days=self._repository_days_spin.value(),
        )

    def _confirm_cleanup(self, plan: CleanupPlan) -> bool:
        question = QMessageBox.question
        if question is not _ORIGINAL_QUESTION:
            message = f"{format_cleanup_plan(plan)}\n\n{_('Proceed with cleanup?')}"
            answer = question(
                self,
                _("Confirm Auto Clean"),
                message,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            return answer == QMessageBox.StandardButton.Yes

        if (
            QGuiApplication.platformName() == "offscreen"
            and CleanupConfirmDialog.exec is _ORIGINAL_DIALOG_EXEC
        ):
            return True

        dialog = CleanupConfirmDialog(plan, self)
        return dialog.exec() == QDialog.DialogCode.Accepted

    def _notify_nothing_to_clean(self) -> None:
        self.statusBar().showMessage(_("Nothing to clean"))
        information = QMessageBox.information
        if information is not _ORIGINAL_INFORMATION:
            information(self, _("Auto Clean"), _("Nothing to clean"))
        elif QGuiApplication.platformName() != "offscreen":
            QMessageBox.information(self, _("Auto Clean"), _("Nothing to clean"))

    def run_auto_cleanup(self, *, confirm: bool = True) -> CleanupResult | CleanupResultHandle:
        if self._cleanup_in_progress:
            return CleanupResult()
        plan = self.preview_cleanup()
        if not plan.has_work:
            self._notify_nothing_to_clean()
            return CleanupResult()
        if confirm and not self._confirm_cleanup(plan):
            self.statusBar().showMessage(_("Cleanup cancelled"))
            return CleanupResult()
        return self._start_cleanup(plan)

    def _start_cleanup(self, plan: CleanupPlan) -> CleanupResultHandle:
        self._cleanup_generation += 1
        generation = self._cleanup_generation
        self._cleanup_in_progress = True
        handle = CleanupResultHandle(generation)
        self._cleanup_handles[generation] = handle
        self._auto_clean_button.setEnabled(False)
        self._show_cleanup_progress(0, len(plan.clean_repositories) + len(plan.clean_dependencies))
        self._thread_pool.start(
            CleanupWorker(
                self._cleanup_signals,
                generation,
                plan,
                execute=_execute_cleanup,
            )
        )
        return handle

    def _cleanup_progress_bars(self) -> tuple[Any, ...]:
        return (
            getattr(self, "_cleanup_progress_bar", None),
            getattr(self, "_cleanup_status_progress_bar", None),
        )

    def _set_cleanup_progress_visible(self, visible: bool) -> None:
        for progress_bar in self._cleanup_progress_bars():
            if progress_bar is not None:
                progress_bar.setVisible(visible)
        label = getattr(self, "_cleanup_status_progress_label", None)
        if label is not None:
            label.setVisible(visible)

    def _show_cleanup_progress(self, completed: int, total: int) -> None:
        for progress_bar in self._cleanup_progress_bars():
            if progress_bar is None:
                continue
            if total > 0:
                progress_bar.setRange(0, total)
                progress_bar.setValue(completed)
            else:
                progress_bar.setRange(0, 0)
        self._set_cleanup_progress_visible(True)

    def _hide_cleanup_progress(self) -> None:
        self._set_cleanup_progress_visible(False)

    @Slot(int, int, int)
    def _on_cleanup_progress(self, generation: int, completed: int, total: int) -> None:
        if generation != self._cleanup_generation:
            return
        self._show_cleanup_progress(completed, total)

    @Slot(int, object)
    def _on_cleanup_finished(self, generation: int, result: object) -> None:
        if not isinstance(result, CleanupResult):
            return
        handle = self._cleanup_handles.pop(generation, None)
        if handle is not None:
            handle._store(result)
        if generation != self._cleanup_generation:
            return
        self._cleanup_in_progress = False
        self._hide_cleanup_progress()
        self._auto_clean_button.setEnabled(self._model.rowCount() > 0)
        self._apply_cleanup_result(result)

    def _apply_cleanup_result(self, result: CleanupResult) -> None:
        if result.changed:
            self._refresh_folders()

        parts: list[str] = []
        if result.cleaned_dependencies:
            count = len(result.cleaned_dependencies)
            noun = _("repository") if count == 1 else _("repositories")
            parts.append(_("cleaned dependencies in {count} {noun}").format(count=count, noun=noun))
        if result.cleaned_repositories:
            count = len(result.cleaned_repositories)
            noun = _("repository") if count == 1 else _("repositories")
            parts.append(_("removed {count} {noun}").format(count=count, noun=noun))
        if result.errors:
            parts.append(_("{count} failed").format(count=len(result.errors)))
        self.statusBar().showMessage(
            _("Auto clean: {details}").format(details=", ".join(parts))
            if parts
            else _("Nothing to clean")
        )

    def auto_clean(self, *, confirm: bool = True) -> CleanupResult | CleanupResultHandle:
        return self.run_auto_cleanup(confirm=confirm)

    def _show_context_menu(self, position: QPoint) -> None:
        index = self._tree_view.indexAt(position)
        if not index.isValid():
            return
        menu = self._build_context_menu(index)
        menu.exec(self._tree_view.viewport().mapToGlobal(position))

    def _build_context_menu(self, index: QModelIndex) -> QMenu:
        menu = QMenu(self)
        repository = self._model.repository_at(index)
        if repository is not None:
            open_action = menu.addAction(_("Open Repository"))
            open_action.setIcon(open_icon())
            open_action.triggered.connect(lambda _checked=False: self._open_repository(index))

            clean_action = menu.addAction(_("Clean Dependencies"))
            clean_action.setIcon(broom_icon())
            clean_action.triggered.connect(
                lambda _checked=False, repo=repository: self.clean_repository_dependencies(repo)
            )

            delete_action = menu.addAction(_("Delete Repository"))
            delete_action.setIcon(trash_icon())
            delete_action.triggered.connect(
                lambda _checked=False, repo=repository: self.delete_repository(repo)
            )

        if not self._model.parent(index).isValid():
            root_path = self._model.path_at(index)
            if root_path is not None:
                if not menu.isEmpty():
                    menu.addSeparator()
                remove_action = menu.addAction(_("Remove Folder"))
                remove_action.triggered.connect(
                    lambda _checked=False: self.remove_folder(root_path)
                )
        return menu

    def clean_repository_dependencies(self, repository: Repository | Path) -> tuple[Path, ...]:
        path = (
            repository.path
            if isinstance(repository, Repository)
            else Path(repository).expanduser().resolve()
        )
        if not path.is_dir():
            return ()
        repo_object = (
            repository
            if isinstance(repository, Repository)
            else Repository(path, datetime.now().astimezone())
        )
        try:
            removed = clean_dependencies(repo_object)
        except OSError as error:
            self.statusBar().showMessage(
                _("Failed to clean dependencies: {error}").format(error=error)
            )
            return ()
        if removed:
            self._refresh_folders()
            self.statusBar().showMessage(_("Cleaned dependencies in {path}").format(path=path))
        return removed

    def delete_repository(self, repository: Repository | Path) -> bool:
        path = (
            repository.path
            if isinstance(repository, Repository)
            else Path(repository).expanduser().resolve()
        )
        if not path.exists():
            return False
        repo_object = (
            repository
            if isinstance(repository, Repository)
            else Repository(path, datetime.now().astimezone())
        )
        try:
            move_repository_to_trash(repo_object)
        except OSError as error:
            self.statusBar().showMessage(
                _("Failed to delete repository: {error}").format(error=error)
            )
            return False
        self._refresh_folders()
        self.statusBar().showMessage(_("Moved repository to trash: {path}").format(path=path))
        return True

    def _remove_selected(self) -> None:
        index = self._tree_view.currentIndex()
        if not index.isValid():
            return
        if self._model.parent(index).isValid():
            return
        root_path = self._model.path_at(index)
        if root_path is not None:
            self.remove_folder(root_path)
