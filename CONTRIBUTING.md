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

## Requirements

- Linux with a desktop environment (X11 or Wayland), Windows, or macOS
- Python 3.11 or newer
- PySide6 6.8 or newer (installed automatically)
- Xcode Command Line Tools for building the macOS DMG (`iconutil`, `hdiutil`, `codesign`)

## Development

The development setup requires the GNU gettext tools (`xgettext`, `msgmerge`, `msgfmt`).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e . --group dev
```

Run the application:

```bash
python -m repomaid
```

Update translation catalogs from source strings and compile `.mo` files:

```bash
make          # extract messages, update .po files, and compile .mo files
make po       # only update .po files from source strings
make mo       # only compile .po files to .mo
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

Compile translation catalogs first, then build:

```bash
make
python -m build
```

This produces a source distribution and a wheel in `dist/`. The wheel installs the
compiled `.mo` translation catalogs together with the `repomaid` executable, desktop
entry, AppStream metadata and icon.

To build an AppImage:

```bash
make appimage
```

The build script installs missing dependencies with `zypper` on openSUSE and writes
`dist/me.guoyunhe.repomaid-<version>-linux-<arch>.AppImage`. The AppImage bundles only the Repo
Maid Python package: it runs with the system `python3` (3.11 or newer) and system PySide6/Qt 6
(6.8 or newer), which must be installed on the target system. Install PySide6 for your system
Python first (for example `python3-pyside6` on openSUSE or `python3-pyside6.qtcore
python3-pyside6.qtgui python3-pyside6.qtwidgets python3-pyside6.qtsvg` on Ubuntu). Use
`USE_CONTAINER=always` to build inside a podman container (the image defaults to
`registry.opensuse.org/opensuse/tumbleweed` and can be changed with `CONTAINER_IMAGE`), or
`USE_CONTAINER=never` to disable the container fallback. Set `SKIP_SMOKE_TEST=1` to skip the
headless version check of the finished AppImage.

To build a macOS application bundle and DMG (on macOS):

```bash
python3 -m pip install -e . pyinstaller
make macos
```

This writes `dist/me.guoyunhe.repomaid-<version>-macos-<arch>.dmg` containing
`Repo Maid.app`. The script fetches Breeze icons, compiles translations, renders the
application icon, runs PyInstaller, signs the bundle ad-hoc, and runs an offscreen version
smoke test. Use `python3 scripts/build-macos.py --skip-smoke-test` to skip the smoke test
or `--no-fetch-breeze` to require previously fetched icons.

### Release artifacts

Publishing a GitHub release runs the `Release` workflow in
`.github/workflows/release.yml`. It builds:

- `me.guoyunhe.repomaid-<version>-linux-x86_64.AppImage` on `ubuntu-latest` with
  `scripts/build-appimage.sh`
- `me.guoyunhe.repomaid-<version>-linux-aarch64.AppImage` on `ubuntu-26.04-arm` with
  `scripts/build-appimage.sh`
- `me.guoyunhe.repomaid-<version>-win-x64.exe` on Windows with
  `scripts/build-windows.ps1 -Mode onefile`
- `me.guoyunhe.repomaid-<version>-win-arm64.exe` on Windows 11 ARM with
  `scripts/build-windows.ps1 -Mode onefile`
- `me.guoyunhe.repomaid-<version>-macos-arm64.dmg` on `macos-15` with
  `scripts/build-macos.py`
- `me.guoyunhe.repomaid-<version>-macos-x64.dmg` on `macos-15-intel` with
  `scripts/build-macos.py`

All artifacts are uploaded to the release. The workflow can also be dispatched manually with
the tag of an existing release to rebuild its assets.

For a per-user menu entry from a source checkout:

```bash
install -Dm644 data/me.guoyunhe.repomaid.desktop ~/.local/share/applications/me.guoyunhe.repomaid.desktop
install -Dm644 data/me.guoyunhe.repomaid.metainfo.xml ~/.local/share/metainfo/me.guoyunhe.repomaid.metainfo.xml
install -Dm644 data/me.guoyunhe.repomaid.svg ~/.local/share/icons/hicolor/scalable/apps/me.guoyunhe.repomaid.svg
```

Make sure the `repomaid` executable is available in `PATH` (for example
`~/.local/bin`) so the desktop entry can launch it.

## Project layout

```text
CONTRIBUTING.md                        Contribution and development guide
Makefile                               Update .po catalogs, compile .mo files, build AppImage and macOS DMG
.github/workflows/release.yml          Build AppImage, Windows executable and macOS DMG on release
scripts/
  build-appimage.sh                    Build an AppImage using system Python, PySide6 and appimagetool
  build-macos.py                       Build a macOS app bundle and DMG with PyInstaller
  build-windows.ps1                    Build a standalone Windows executable with Nuitka
  fetch-breeze-assets.py               Fetch KDE Breeze icons for Windows and macOS
data/                                  Desktop entry, AppStream metadata, icon and screenshots
po/                                    Chinese gettext catalogs (.po sources and compiled .mo files)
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
  paths.py                             Platform-specific configuration and cache paths
  cache.py                             Unified cache for tree and repository metadata
  cleanup.py                           Dependency and repository cleanup logic
  trash.py                             Freedesktop trash integration
  git.py                               Uncommitted/unpushed Git status detection
  languages.py                         Programming language detection by extension
  repositories.py                      Git repository discovery and sizing
  theme.py                             Linux theme-aware warning and error colors
  i18n.py                              Gettext localization support
  resources.py                         Linux theme icon lookup
tests/                                 Pytest suite
```
