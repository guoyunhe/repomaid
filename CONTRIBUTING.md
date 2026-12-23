# Contributing

Thank you for contributing to Repo Maid! This document covers development setup, testing,
packaging, and the project layout.

## Linux desktop integration

Everything is registered under the application ID `me.guoyunhe.repomaid`:

| Resource           | Source file                              | Installed path                                               |
| ------------------ | ---------------------------------------- | ------------------------------------------------------------ |
| Desktop entry      | `data/me.guoyunhe.repomaid.desktop`      | `share/applications/me.guoyunhe.repomaid.desktop`            |
| AppStream metadata | `data/me.guoyunhe.repomaid.metainfo.xml` | `share/metainfo/me.guoyunhe.repomaid.metainfo.xml`           |
| Scalable icon      | `data/me.guoyunhe.repomaid.svg`          | `share/icons/hicolor/scalable/apps/me.guoyunhe.repomaid.svg` |

The wheel built from this project ships these files in the standard Freedesktop
locations under the installation prefix, so distribution packages, Flatpak bundles and
system-wide installs work out of the box.

Screenshots referenced by the AppStream metadata are published from the repository via
GitHub raw URLs under `data/screenshots/`.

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
CONTRIBUTING.md                        Contribution and development guide
data/                                  Desktop entry, AppStream metadata, icon and screenshots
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
