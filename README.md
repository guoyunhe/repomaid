<div align="center">

[English](README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md)

</div>

# Repo Maid

Repo Maid is a Python 3 + Qt 6 desktop application for GNU/Linux, Windows and macOS that
keeps local Git repositories spotless by sweeping away stale projects.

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

## Installation

### openSUSE Tumbleweed

```bash
sudo zypper addrepo https://download.opensuse.org/repositories/X11:Utilities/openSUSE_Tumbleweed/X11:Utilities.repo
sudo zypper refresh
sudo zypper install repomaid
```

### openSUSE Leap 16.1

```bash
sudo zypper addrepo https://download.opensuse.org/repositories/X11:Utilities/16.1/X11:Utilities.repo
sudo zypper refresh
sudo zypper install repomaid
```

### openSUSE Leap 16.0

```bash
sudo zypper addrepo https://download.opensuse.org/repositories/X11:Utilities/16.0/X11:Utilities.repo
sudo zypper refresh
sudo zypper install repomaid
```

### Other Linux distros

Download the AppImage from the [releases page](https://github.com/guoyunhe/repomaid/releases).
Choose the `x86_64` build for Intel/AMD processors or the `aarch64` build for ARM64 devices.
The AppImage uses your system Python 3.11 or newer. PySide6 and Qt 6 are bundled, so no PySide6
or Qt 6 installation is required on your system.

### Windows

Download the `.exe` from the [releases page](https://github.com/guoyunhe/repomaid/releases) and
run it. Choose the `x64` build for Intel/AMD processors or the `arm64` build for Windows on
ARM devices.

### macOS

Download the `.dmg` from the [releases page](https://github.com/guoyunhe/repomaid/releases),
open it, and drag Repo Maid to Applications.

Choose the `arm64` build for Apple Silicon or the `x64` build for Intel Macs. Release
builds are ad-hoc signed and not notarized; if macOS blocks the first launch, allow Repo
Maid in System Settings → Privacy & Security or right-click the app and choose Open.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for development setup, testing, packaging, and
project structure.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
