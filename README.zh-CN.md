<div align="center">

[English](README.md) | **简体中文** | [繁體中文](README.zh-TW.md)

</div>

# Repo Maid

Repo Maid 是一款基于 Python 3 和 Qt 6 的 GNU/Linux、Windows 和 macOS 桌面应用，可清理陈旧项目，
让你的本地 Git 仓库始终保持整洁。

- 📁 扫描多个文件夹，并在原生树视图中浏览仓库
- 💾 记住扫描过的文件夹，并可随时移除
- 📦 显示仓库大小和依赖大小（`node_modules`、`vendor`、`.venv` 等）
- 🕒 显示最后修改时间，并高亮清理期限
- 🌿 检测未提交的改动和未推送的本地提交
- 🧠 根据文件扩展名检测主要编程语言
- 🔃 按名称、大小、依赖、最后修改时间、Git 状态或语言排序
- 🧹 异步自动清理陈旧依赖或仓库，显示进度并支持可配置阈值
- ⚡ 缓存结果并显示后台扫描进度，加快启动速度
- 🌐 支持简体中文（`zh_CN`）和繁体中文（`zh_TW`）界面

## 截图

![Repo Maid 主窗口](data/screenshots/main-window-light.jpg)

![深色模式下的 Repo Maid 主窗口](data/screenshots/main-window-dark.jpg)

## 安装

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

### 其他 Linux 发行版

从[发布页面](https://github.com/guoyunhe/repomaid/releases)下载 AppImage。Intel/AMD
处理器请选择 `x86_64` 版本，ARM64 设备请选择 `aarch64` 版本。AppImage 使用系统的 Python
3.11 或更高版本运行，并内置 PySide6 和 Qt 6，无需在系统上安装 PySide6 或 Qt 6。

### Windows

从[发布页面](https://github.com/guoyunhe/repomaid/releases)下载 `.exe` 并直接运行。Intel/AMD
处理器请选择 `x64` 版本，Windows on ARM 设备请选择 `arm64` 版本。

### macOS

从[发布页面](https://github.com/guoyunhe/repomaid/releases)下载 `.dmg`，打开后将 Repo Maid
拖入“应用程序”文件夹。

Apple Silicon 芯片请选择 `arm64` 版本，Intel 芯片请选择 `x64` 版本。发布版本使用临时签名
（ad-hoc），未经过 Apple 公证；如果 macOS 阻止首次打开，请在“系统设置”→“隐私与安全性”中
允许 Repo Maid，或右键点击应用并选择“打开”。

## 参与贡献

开发环境搭建、测试、打包和项目结构请参见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 许可证

GPL-3.0-or-later。参见 [LICENSE](LICENSE)。
