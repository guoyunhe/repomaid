# Repo Maid

Repo Maid is a Python 3 + Qt 6 desktop application for GNU/Linux that keeps local
Git repositories spotless by sweeping away stale projects.

- 📁 Scan multiple folders and browse repositories in a native tree view
- 💾 Remember scanned folders between sessions and remove them at any time
- 📦 Show repository size and dependency size (`node_modules`, `vendor`, `.venv`, etc.)
- 🕒 Show last modified time with cleanup deadline highlighting
- 🌿 Detect uncommitted changes and unpushed local commits
- 🧠 Detect the main programming language by file extension
- 🔃 Sort by name, size, dependencies, last modified time, Git status, or language
- 🧹 Auto clean stale dependencies or repositories with configurable thresholds
- ⚡ Cache results and refresh in background threads for fast startup
- 🌐 Localized in Simplified Chinese (`zh_CN`) and Traditional Chinese (`zh_TW`)

## Screenshots

![Repo Maid main window](data/screenshots/main-window-light.jpg)

![Repo Maid main window in dark mode](data/screenshots/main-window-dark.jpg)

## Automatic cleanup

Set a dependency cleanup threshold and a longer repository cleanup threshold in days,
then click **Auto Clean**:

- Repositories older than the dependency threshold have their dependency folders
  (`node_modules`, `vendor`, `.venv`, etc.) removed.
- Repositories older than the repository threshold are removed entirely.
- The age is measured from each repository's last modified time.
- Before cleanup, a confirmation dialog with scrollable details lists the dependency
  folders to remove, the repositories to delete, and the estimated space to be freed.
- Repository context-menu actions allow cleaning dependencies or moving the repository to
  the system trash immediately.
- Last modified timestamps are colored using Linux theme-aware warning and error colors:
  warning when dependencies are due for cleanup, error when the repository is due for
  cleanup.
- Repositories with uncommitted changes or local commits not pushed to a remote are
  shown in the **Uncommitted** and **Unpushed** columns and are never auto-cleaned.
- Repository size, dependency size, language, and the scanned folder/repository tree are
  cached together in `~/.config/me.guoyunhe.repomaid/cache.json`. Cached sizes are reused
  on startup when the repository folder and top-level entry timestamps are unchanged,
  avoiding expensive recalculation; changed repositories are recalculated in background
  threads.
- The cached tree is loaded synchronously on startup so the tree appears immediately,
  while a background refresh rescans folders and updates sizes, status and language data.

## Localization

Repo Maid uses gettext and detects the system locale (`LANGUAGE`, `LC_ALL`,
`LC_MESSAGES`, `LANG`). Simplified Chinese (`zh_CN`) and Traditional Chinese (`zh_TW`)
translations are included. Set `REPOMAID_LANG=zh_CN` or `REPOMAID_LANG=zh_TW` to override
the detected language.

## Linux desktop integration

Everything is registered under the application ID `me.guoyunhe.repomaid`:

| Resource           | Source file                              | Installed path                                               |
| ------------------ | ---------------------------------------- | ------------------------------------------------------------ |
| Desktop entry      | `data/me.guoyunhe.repomaid.desktop`      | `share/applications/me.guoyunhe.repomaid.desktop`            |
| AppStream metadata | `data/me.guoyunhe.repomaid.metainfo.xml` | `share/metainfo/me.guoyunhe.repomaid.metainfo.xml`           |
| Scalable icon      | `data/me.guoyunhe.repomaid.svg`          | `share/icons/hicolor/scalable/apps/me.guoyunhe.repomaid.svg` |

The wheel built from this project ships all three files in the standard
Freedesktop locations under the installation prefix, so distribution packages,
Flatpak bundles and system-wide installs work out of the box.

## Requirements

- Linux with a desktop environment (X11 or Wayland)
- Python 3.11 or newer
- PySide6 6.8 or newer (installed automatically)

## Development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e . --group dev
```

Run the application:

```bash
repo-maid
# or
python -m repomaid
```

Run linting and tests:

```bash
ruff check .
ruff format --check .
pytest
```

Validate desktop integration metadata:

```bash
desktop-file-validate data/me.guoyunhe.repomaid.desktop
appstreamcli validate --no-net data/me.guoyunhe.repomaid.metainfo.xml
```

## Packaging

```bash
python -m build
```

This produces a source distribution and a wheel in `dist/`. The wheel installs
the `repo-maid` executable plus the desktop entry, AppStream metadata and icon.

For a per-user menu entry from a source checkout:

```bash
install -Dm644 data/me.guoyunhe.repomaid.desktop ~/.local/share/applications/me.guoyunhe.repomaid.desktop
install -Dm644 data/me.guoyunhe.repomaid.metainfo.xml ~/.local/share/metainfo/me.guoyunhe.repomaid.metainfo.xml
install -Dm644 data/me.guoyunhe.repomaid.svg ~/.local/share/icons/hicolor/scalable/apps/me.guoyunhe.repomaid.svg
```

Make sure the `repo-maid` executable is available in `PATH` (for example
`~/.local/bin`) so the desktop entry can launch it.

## Project layout

```text
data/                                  Desktop entry, AppStream metadata and icon
repomaid/
  __main__.py                          `python -m repomaid` entry point
  app.py                               QApplication setup and CLI entry point
  window.py                            Main window lifecycle and folder management
  header_bar.py                        Header widget with scan button
  cleanup_settings_bar.py              Cleanup settings and auto clean widget
  empty_state_widget.py                Empty state placeholder widget
  repository_tree_view.py              Repository tree view widget
  cleanup_actions.py                   Cleanup settings, dialog and repository actions
  cleanup_confirm_dialog.py            Scrollable cleanup confirmation dialog
  workers.py                           Background scan and size workers
  model.py                             Qt tree model for folders and repositories
  config.py                            Persistent folders and cleanup settings
  cache.py                             Unified cache for tree and repository metadata
  cleanup.py                           Dependency and repository cleanup logic
  trash.py                             Freedesktop trash integration
  git.py                               Uncommitted/unpushed Git status detection
  languages.py                         Programming language detection by extension
  repositories.py                      Git repository discovery and sizing
  theme.py                             Linux theme-aware warning and error colors
  i18n.py                              Gettext localization support
  locale/                              Chinese gettext catalogs (.po sources)
  resources.py                         Linux theme icon lookup
tests/                                 Pytest suite
```

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
