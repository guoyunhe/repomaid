<div align="center">

[English](README.md) | [简体中文](README.zh-CN.md) | **繁體中文**

</div>

# Repo Maid

Repo Maid 是一款以 Python 3 與 Qt 6 打造的 GNU/Linux 桌面應用程式，可清理陳舊專案，
讓你的本機 Git 儲存庫保持整潔。

- 📁 掃描多個資料夾，並在原生樹狀檢視中瀏覽儲存庫
- 💾 記住掃描過的資料夾，並可隨時移除
- 📦 顯示儲存庫大小和相依性大小（`node_modules`、`vendor`、`.venv` 等）
- 🕒 顯示最後修改時間，並醒目標示清理期限
- 🌿 偵測未提交的變更和尚未推送的本機提交
- 🧠 依副檔名偵測主要程式語言
- 🔃 依名稱、大小、相依性、最後修改時間、Git 狀態或語言排序
- 🧹 非同步自動清理陳舊相依性或儲存庫，顯示進度並支援可設定門檻
- ⚡ 快取結果並顯示背景掃描進度，加快啟動速度
- 🌐 支援簡體中文（`zh_CN`）與繁體中文（`zh_TW`）介面

## 螢幕截圖

![Repo Maid 主視窗](data/screenshots/main-window-light.jpg)

![深色模式下的 Repo Maid 主視窗](data/screenshots/main-window-dark.jpg)

## 在地化

Repo Maid 使用 gettext 並偵測系統地區設定（`LANGUAGE`、`LC_ALL`、
`LC_MESSAGES`、`LANG`）。內建簡體中文（`zh_CN`）與繁體中文（`zh_TW`）
翻譯。設定 `REPOMAID_LANG=zh_CN` 或 `REPOMAID_LANG=zh_TW` 可覆寫
偵測到的語言。

## 系統需求

- 具有桌面環境的 Linux（X11 或 Wayland）
- Python 3.11 或更新版本
- PySide6 6.8 或更新版本（會自動安裝）

## 參與貢獻

開發環境設定、測試、封裝與專案結構請參見 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 授權條款

GPL-3.0-or-later。參見 [LICENSE](LICENSE)。
