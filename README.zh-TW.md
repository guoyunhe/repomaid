<div align="center">

[English](README.md) | [简体中文](README.zh-CN.md) | **繁體中文**

</div>

# Repo Maid

Repo Maid 是一款以 Python 3 與 Qt 6 打造的 GNU/Linux、Windows 與 macOS 桌面應用程式，可清理陳舊專案，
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

## 安裝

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

### 其他 Linux 發行版

從[發行頁面](https://github.com/guoyunhe/repomaid/releases)下載 AppImage。Intel/AMD
處理器請選擇 `x86_64` 版本，ARM64 裝置請選擇 `aarch64` 版本。AppImage 使用系統的 Python
3.11 或更新版本執行，並內建 PySide6 與 Qt 6，無需在系統上安裝 PySide6 或 Qt 6。

### Windows

從[發行頁面](https://github.com/guoyunhe/repomaid/releases)下載 `.exe` 並直接執行。Intel/AMD
處理器請選擇 `x64` 版本，Windows on ARM 裝置請選擇 `arm64` 版本。

### macOS

從[發行頁面](https://github.com/guoyunhe/repomaid/releases)下載 `.dmg`，開啟後將 Repo Maid
拖入「應用程式」檔案夾。

Apple Silicon 晶片請選擇 `arm64` 版本，Intel 晶片請選擇 `x64` 版本。發行版本使用臨時簽署
（ad-hoc），未經過 Apple 公證；如果 macOS 阻止首次開啟，請在「系統設定」→「隱私權與安全性」中
允許 Repo Maid，或按右鍵點選應用程式並選擇「打開」。

## 參與貢獻

開發環境設定、測試、封裝與專案結構請參見 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 授權條款

GPL-3.0-or-later。參見 [LICENSE](LICENSE)。
