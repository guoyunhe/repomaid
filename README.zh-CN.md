<div align="center">

[English](README.md) | **简体中文** | [繁體中文](README.zh-TW.md)

</div>

# Repo Maid

Repo Maid 是一款基于 Python 3 和 Qt 6 的 GNU/Linux 桌面应用，可清理陈旧项目，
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

## 本地化

Repo Maid 使用 gettext 并检测系统区域设置（`LANGUAGE`、`LC_ALL`、
`LC_MESSAGES`、`LANG`）。内置简体中文（`zh_CN`）和繁体中文（`zh_TW`）
翻译。设置 `REPOMAID_LANG=zh_CN` 或 `REPOMAID_LANG=zh_TW` 可覆盖
检测到的语言。

## 系统要求

- 带桌面环境的 Linux（X11 或 Wayland）
- Python 3.11 或更高版本
- PySide6 6.8 或更高版本（会自动安装）

## 参与贡献

开发环境搭建、测试、打包和项目结构请参见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 许可证

GPL-3.0-or-later。参见 [LICENSE](LICENSE)。
