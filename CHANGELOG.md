# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.8.0] - 2026-12-29

### Added

- Language detection respects `.gitignore` and `.gitattributes` (including `linguist-*`
  attributes) in Git repositories, falling back to directory scanning outside Git.
- Dart/Flutter dependency folders (`.dart_tool`, `.pub-cache`, `.pub`) are included in
  dependency size calculations and cleanup previews.

### Changed

- AppImage packaging now bundles Python, PySide6 and Qt 6 from Ubuntu packages, so it no longer
  depends on system Python, Qt or PySide.

### Fixed

- Dart/Flutter repositories with ignored build outputs or vendored/generated files are no longer
  misdetected as C.

## [0.7.0] - 2026-12-27

### Changed

- AppImage packaging now uses appimage-builder and the distribution `python3-pyside6` bindings
  (without Qt libraries), so it uses system Python 3.11 or newer, system Qt 6, and system PySide6
  when available.

### Fixed

- Linux AppImage builds no longer bundle Python, Qt or system libraries and launch with the host
  Python and glibc.

## [0.6.0] - 2026-12-26

### Added

- AppImage packaging now bundles only the Repo Maid Python package, and launches with the system
  Python 3.11 or newer and system PySide6/Qt 6 (6.8 or newer).

### Changed

- GitHub Actions release builds now use the latest Ubuntu runners (`ubuntu-latest` and
  `ubuntu-26.04-arm`).

### Fixed

- Windows builds now bundle Qt base translations, and localization handles UTF-8 BOM PO files and
  `zh-Hant`/`CHT` language codes.

## [0.5.0] - 2026-12-26

### Added

- GitHub Actions release workflow now builds and attaches Linux `aarch64` AppImages and
  Windows ARM64 executables alongside the existing x86_64 builds.

### Changed

- Resolve configuration, cache, and KDE theme file paths through Qt's standard paths,
  using platform-appropriate directories on Linux, macOS, and Windows while keeping
  legacy config files discoverable.

## [0.4.0] - 2026-12-26

### Added

- macOS application packaging: standalone `Repo Maid.app` bundle and `.dmg` disk image for
  Apple Silicon (`arm64`) and Intel (`x64`) Macs.
- GitHub Actions release workflow now builds and attaches macOS DMGs alongside the Linux
  AppImage and Windows executable.

### Changed

- Use macOS standard `~/Library/Application Support` and `~/Library/Caches` directories for
  configuration and cache files on macOS.
- Use Qt's system menu roles and standard Delete shortcut on macOS, and detect the system
  language through Qt's locale instead of POSIX environment variables.

## [0.3.0] - 2026-12-26

### Added

- Windows platform support, including cross-platform trash handling, Windows Git status
  checks, Breeze icon fallback, dark mode detection, and compact Windows 11 menu bar styling.
- Nuitka-based packaging script for Windows executables.
- GitHub Actions workflow that builds the Linux AppImage and Windows executable and
  attaches them to published releases.

## [0.2.0] - 2026-12-23

### Changed

- Run auto cleanup asynchronously and show scan and cleanup progress in the status bar.

### Fixed

- Skip repositories without dependencies during cleanup.
- Show a message box when nothing is cleaned.

## [0.1.0] - 2026-12-23

### Added

- Scan folders for local Git repositories and display them in a tree view.
- Remember scanned folders between sessions and remove them from the tree.
- Show repository size, dependency folder size (`node_modules`, `vendor`, `.venv`, etc.),
  last modified time, uncommitted changes, unpushed commits, and main programming
  language.
- Sort the repository tree by name, size, dependencies, last modified time, uncommitted
  state, unpushed state, or language.
- Automatic cleanup with configurable dependency and repository cleanup thresholds in
  days; repositories with uncommitted changes or unpushed commits are protected.
- Scrollable cleanup confirmation dialog listing affected dependencies and repositories
  and the estimated space to be freed.
- Repository context-menu actions to open, clean dependencies, delete to trash, or remove
  a top-level folder.
- Freedesktop.org trash integration for repository deletion.
- Unified cache in `~/.config/me.guoyunhe.repomaid/cache.json` for the scanned tree and
  repository metadata, loaded on startup with background refresh.
- Linux theme-aware warning and error colors for cleanup deadlines and theme icon lookup.
- Gettext localization with Simplified Chinese (`zh_CN`) and Traditional Chinese
  (`zh_TW`) translations.
- Desktop entry, AppStream metadata, and scalable application icon.

### Fixed

- Keep the interface responsive during background scanning and size recalculation.
- Avoid tree header resize stalls caused by `ResizeToContents` during data updates.

[Unreleased]: https://github.com/guoyunhe/repomaid/compare/v0.8.0...HEAD
[0.8.0]: https://github.com/guoyunhe/repomaid/releases/tag/v0.8.0
[0.7.0]: https://github.com/guoyunhe/repomaid/releases/tag/v0.7.0
[0.6.0]: https://github.com/guoyunhe/repomaid/releases/tag/v0.6.0
[0.5.0]: https://github.com/guoyunhe/repomaid/releases/tag/v0.5.0
[0.4.0]: https://github.com/guoyunhe/repomaid/releases/tag/v0.4.0
[0.3.0]: https://github.com/guoyunhe/repomaid/releases/tag/v0.3.0
[0.2.0]: https://github.com/guoyunhe/repomaid/releases/tag/v0.2.0
[0.1.0]: https://github.com/guoyunhe/repomaid/releases/tag/v0.1.0
