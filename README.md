<div align="center">

[English](README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md)

</div>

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
- 🧹 Auto clean stale dependencies or repositories asynchronously with progress and
  configurable thresholds
- ⚡ Cache results and show background scan progress for a fast, responsive startup
- 🌐 Localized in Simplified Chinese (`zh_CN`) and Traditional Chinese (`zh_TW`)

## Screenshots

![Repo Maid main window](data/screenshots/main-window-light.jpg)

![Repo Maid main window in dark mode](data/screenshots/main-window-dark.jpg)

## Localization

Repo Maid uses gettext and detects the system locale (`LANGUAGE`, `LC_ALL`,
`LC_MESSAGES`, `LANG`). Simplified Chinese (`zh_CN`) and Traditional Chinese (`zh_TW`)
translations are included. Set `REPOMAID_LANG=zh_CN` or `REPOMAID_LANG=zh_TW` to override
the detected language.

## Requirements

- Linux with a desktop environment (X11 or Wayland)
- Python 3.11 or newer
- PySide6 6.8 or newer (installed automatically)

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for development setup, testing, packaging, and
project structure.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
