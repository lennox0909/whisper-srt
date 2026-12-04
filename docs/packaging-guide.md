# 打包 Windows 執行檔與發布 Release 完整指南

本專案提供兩種 Windows 打包模式，依使用對象選擇：

| 模式 | 腳本 | 產出 | 適用情境 |
| --- | --- | --- | --- |
| **GUI 單一執行檔（推薦）** | `.\build_exe.ps1` | `dist\<exe_name>.exe` | 一般使用者雙擊開啟、支援拖曳檔案與資料夾、免解壓縮資料夾 |
| **CLI 資料夾版 + ZIP** | `.\build_intel_gpu.ps1` | `dist\mp4_to_srt_intel_gpu_YYYY-MM-DD.zip` | 命令列自動化腳本呼叫、啟動免重複解壓縮 |

---

## 一、GUI 單一執行檔（`build_exe.ps1`）

### 1. 設定標題、版本號與檔名

所有介面文字與產出檔名統一在專案根目錄的 `app_config.yml` 管理：

```yaml
app:
  window_title: "{title} v{version}"
  title: "Whisper SRT 轉錄工具 — Intel GPU (OpenVINO)"
  subtitle: "支援 Intel 內顯 / Arc GPU (OpenVINO GenAI) 批次轉錄繁體中文 SRT 字幕"
  version: "1.0.0"

build:
  exe_name: "WhisperSRT-IntelGPU"
```

> **免重打包小技巧**：如果在已打包好的 `.exe` 同一資料夾放置外部 `app_config.yml`，程式啟動時會優先讀取外部設定檔覆寫標題與副標題。

### 2. 執行本機打包

```powershell
# 完整安裝相依套件並打包（初次或更新 requirements-intel-gui.txt 後執行）
.\build_exe.ps1

# 僅修改程式碼或 app_config.yml 時，跳過 pip 安裝加速打包
.\build_exe.ps1 -SkipInstall
```

打包設定位於 `mp4_to_srt_intel_gpu_gui.spec`，會自動收錄 `openvino`、`openvino_genai`、`openvino_tokenizers`、`opencc`、`av`、`certifi`、`tkinterdnd2` 與 `app_config.yml`，並排除 `faster_whisper` / `ctranslate2` / `torch` 等非必要大型套件以縮減體積。

### 3. 發布本機建置至 GitHub Release

確認已安裝並登入 GitHub CLI（`winget install GitHub.cli` → `gh auth login`），編輯 `RELEASE_NOTES.md` 後執行：

```powershell
# 直接上傳既有的 dist\<exe_name>.exe
.\publish_release.ps1

# 先建立草稿，確認無誤再於 GitHub 網頁公開
.\publish_release.ps1 -Draft

# 先重新打包再發布
.\publish_release.ps1 -Rebuild -SkipInstall

# 自訂 Tag 或 Release 標題
.\publish_release.ps1 -Tag v1.0.1 -Title "v1.0.1 — 修正拖曳功能"
```

### 4. GitHub Actions 雲端建置（選用）

`.github/workflows/build-windows-exe.yml` 已設定為**純手動觸發（`workflow_dispatch`）**，不會與本機發布的 Release 互相覆蓋。需要雲端建置時，至 GitHub 專案的 **Actions → Build Windows Single EXE (Intel GPU GUI) → Run workflow** 即可下載建置產物。

---

## 二、CLI 資料夾版與自動壓縮 ZIP（`build_intel_gpu.ps1`）

若需要打包命令列版 `mp4_to_srt_intel_gpu.py` 為 `--onedir` 資料夾並產出帶日期的 `.zip` 發布檔：

```powershell
.\build_intel_gpu.ps1
```

腳本會自動完成 6 個階段：
1. 檢查 Python 3.12 虛擬環境（`venv\Scripts\python.exe`）。
2. 檢查並補裝 `openvino-genai`、`av<19`、`opencc-python-reimplemented`、`pyinstaller`。
3. 清理舊的 `build/`、`dist\mp4_to_srt_intel_gpu\` 與暫存 `.spec`。
4. 執行 PyInstaller `--onedir --console` 打包（收錄 OpenVINO、OpenVINO Tokenizers、PyAV、OpenCC）。
5. 驗證 `_internal` 產物並執行 `--help` 測試。
6. 使用 .NET `[System.IO.Compression.ZipFile]::CreateFromDirectory()` 壓縮為 `dist\mp4_to_srt_intel_gpu_YYYY-MM-DD.zip`（繞過 PowerShell 5.1 `Compress-Archive` 的 2 GB 上限，並保留最外層資料夾結構）。

### 部署與維護注意事項

* **資料夾版搬移時需複製整個資料夾**：必須連同 `_internal` 一起複製，不可單獨複製 `.exe`。
* **模型與快取不包進執行檔**：OpenVINO Whisper 模型權重與編譯快取（`ov_cache`）會在目標電腦首次執行時自動下載與建立。
* **中文路徑異常備案**：若在含中文字元的專案路徑下打包遇到編碼異常，將專案複製到純英文路徑（如 `C:\whisper-srt`）重建 `venv` 後再打包即可排除。
* **PowerShell 5.1 編碼**：所有含中文的 `.ps1` 腳本須保存為 **UTF-8 with BOM + CRLF**，詳見 [utf8-bom-notes.md](utf8-bom-notes.md)。
