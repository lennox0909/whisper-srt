# Whisper SRT 轉錄工具（Windows Intel GPU / macOS Apple Silicon / NVIDIA / CPU）

將 `.mp4` 等影片或音訊檔案快速轉錄為**繁體中文 `.srt` 字幕**，內建自動斷句（預設每段最多 20 字，適合 YouTube 閱讀）與 OpenCC 台灣繁體慣用詞轉換（`s2twp`），並透過 `PyAV` 直接解碼影音檔，**不需額外安裝 FFmpeg**。

## 硬體加速方案一覽

| 你的硬體 | 建議使用程式 | 推論引擎 | 特色 |
| --- | --- | --- | --- |
| **Windows — Intel 內顯（UHD / Iris Xe）或 Intel Arc** | `mp4_to_srt_intel_gpu_gui.py`（圖形介面 / `.exe`）<br>`mp4_to_srt_intel_gpu.py`（命令列） | OpenVINO GenAI (INT8) | 支援單一執行檔、拖曳檔案／資料夾、批次轉錄、模型快取沿用 |
| **macOS — Apple Silicon（M1 / M2 / M3 / M4）** | `mp4_to_srt_macos_gui.py`（圖形介面 / `.app`）<br>`mp4_to_srt_macos.py`（命令列） | macOS 系統內建 Apple Speech（免下載模型）<br>*（另有選配 `mlx-whisper` 版）* | 系統內建離線模型、原生台灣繁體 `zh-TW`、支援 Finder 拖曳與批次轉錄，詳見 [macOS 指南](docs/macos-apple-silicon.md) |
| **Windows / Linux — NVIDIA 獨立顯卡（CUDA 12）** | `mp4_to_srt.py` | faster-whisper (CTranslate2) | 詞級時間軸斷句 + VAD 靜音過濾，速度最快 |
| **純 CPU（跨平台）** | `mp4_to_srt.py --device cpu` 或 Intel GPU 介面切 `CPU` | faster-whisper / OpenVINO | 免獨立顯卡即可執行 |

---

## 專案檔案結構

```text
whisper-srt/
├── app_config.yml                   # 統一設定視窗標題、主/副標題、版本號與輸出檔名
├── app_config.py                    # app_config.yml 讀取模組（支援 .exe / .app 同層外部覆寫）
├── whisper_intel_core.py            # Windows Intel GPU (OpenVINO GenAI) 轉錄核心模組
├── mp4_to_srt_intel_gpu_gui.py      # Windows Intel GPU 圖形介面主程式（支援檔案／資料夾拖曳）
├── mp4_to_srt_intel_gpu.py          # Windows Intel GPU 命令列版
├── macos_speech_helper.swift        # macOS 系統內建 Speech.framework 原生輔助程式
├── whisper_macos_speech_core.py     # macOS 系統內建語音模型核心模組（靜音智慧分段）
├── mp4_to_srt_macos_gui.py          # macOS 圖形介面主程式（預設系統內建模型，支援 Finder 拖曳）
├── mp4_to_srt_macos.py              # macOS 命令列版（預設系統內建模型）
├── whisper_mlx_core.py              # macOS Apple Silicon MLX Whisper 選配核心
├── mp4_to_srt_mlx_gui.py            # macOS MLX Whisper 圖形介面（選配）
├── mp4_to_srt_mlx.py                # macOS MLX Whisper 命令列版（選配）
├── mp4_to_srt.py                    # NVIDIA CUDA / CPU 命令列版（faster-whisper）
├── mp4_to_srt_intel_gpu_gui.spec    # PyInstaller 單一執行檔打包設定（Windows）
├── mp4_to_srt_macos_gui.spec        # PyInstaller 應用程式打包設定（macOS 系統內建模型，預設）
├── mp4_to_srt_mlx_gui.spec          # PyInstaller 應用程式打包設定（macOS MLX 選配）
├── setup_venv.ps1                   # Windows 一鍵建立 Python 3.12 虛擬環境與 VS Code 設定
├── setup_venv_macos.sh              # macOS 一鍵編譯 helper、建立虛擬環境與安裝精簡套件
├── build_exe.ps1                    # Windows 一鍵打包 GUI 單一執行檔 (.exe)
├── build_intel_gpu.ps1              # Windows 打包 CLI 資料夾版 (--onedir) 並壓縮日期 ZIP
├── build_macos_app.sh               # macOS 一鍵打包 .app 與發布用 .zip（支援 --mlx 選配）
├── publish_release.ps1              # Windows 一鍵將本機打包的 .exe 發布至 GitHub Release
├── publish_release_macos.sh         # macOS 一鍵將本機打包的 .zip 發布至 GitHub Release
├── requirements-intel-gui.txt       # Windows Intel GPU GUI 與打包相依套件
├── requirements-macos.txt           # macOS 系統內建語音模式精簡相依套件（預設）
├── requirements-macos-mlx.txt       # macOS MLX Whisper 選配相依套件
├── RELEASE_NOTES.md                 # GitHub Release 版本與使用說明範本
├── tests/test_core.py               # 單元測試
└── docs/
    ├── macos-apple-silicon.md       # macOS 系統內建語音模型（與選配 MLX）完整指南
    ├── packaging-guide.md           # Windows / macOS 打包與發布 Release 完整指南
    ├── cli-examples.md              # 命令列單檔與批次轉錄常用範例
    └── utf8-bom-notes.md            # Windows PowerShell 5.1 UTF-8 with BOM 說明
```

---

## 快速開始

### 方式一：Windows 直接下載免安裝單一執行檔（推薦一般使用者）

1. 前往本專案的 [GitHub Releases](../../releases) 下載最新版本的 `.exe` 單一執行檔。
2. 直接雙擊開啟（免安裝 Python 與 FFmpeg）。
3. 拖曳影片／音訊檔或資料夾到清單區，確認參數後點擊 **「開始轉錄」** 即可。

> 首次執行會自動從 Hugging Face 下載 OpenVINO 模型並於 Intel GPU 編譯快取（約 1～3 分鐘），快取位於 `%LOCALAPPDATA%\WhisperSRT_IntelGPU\ov_cache`，第二次起即可快速啟動。

### 方式二：macOS（M1 / M2 / M3 / M4，使用系統內建語音模型、免下載權重）

```bash
xcode-select --install
brew install python@3.12 python-tk@3.12
chmod +x setup_venv_macos.sh
./setup_venv_macos.sh
source venv/bin/activate

# 啟動圖形介面（使用 macOS 系統內建模型，支援 Finder 拖曳）
python mp4_to_srt_macos_gui.py

# 或使用命令列（支援單檔或整個資料夾）
python mp4_to_srt_macos.py "/path/to/video.mp4"
```

詳細說明（包含系統聽寫離線語言包設定、打包 `.app` 與選配 MLX Whisper）請見 [docs/macos-apple-silicon.md](docs/macos-apple-silicon.md)。

---

### 方式三：Windows 從原始碼執行（開發者）

#### 1. 安裝 Python 3.12（可與其他版本並存）

`av`（PyAV）目前與過新的 Python 版本（如 3.14 / 3.15）不相容，請先安裝 Python 3.12：

```powershell
winget install Python.Python.3.12
```

重新開啟終端機後確認：

```powershell
py -3.12 --version
```

#### 2. 建立並啟用虛擬環境

在專案根目錄執行（注意最前面的 `. `）：

```powershell
. .\setup_venv.ps1
```

*(若曾出現 PowerShell 執行原則限制，請先執行一次 `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser`。)*

#### 3. 安裝相依套件並啟動

* **Intel GPU 圖形介面 / CLI（OpenVINO GenAI）**：

```powershell
pip install -r requirements-intel-gui.txt

# 啟動圖形介面
python mp4_to_srt_intel_gpu_gui.py

# 或使用命令列（支援單檔或整個資料夾）
python mp4_to_srt_intel_gpu.py "D:\Videos\我的影片.mp4"
```

* **NVIDIA GPU / 純 CPU 命令列（faster-whisper）**：

```powershell
pip install faster-whisper "av<19" opencc-python-reimplemented

# 若有 NVIDIA 獨顯（CUDA 12），加裝以下兩項：
pip install nvidia-cublas-cu12 nvidia-cudnn-cu12

# 執行轉錄
python mp4_to_srt.py "D:\Videos\我的影片.mp4"
```

更多命令列批次轉錄與參數範例，請見 [docs/cli-examples.md](docs/cli-examples.md)。

---

## 自訂標題、打包單一執行檔與發布 Release

所有標題文字、版本號與輸出檔名皆統一由 [app_config.yml](app_config.yml) 管理：

* **Windows 設定**：編輯 `app`（`title`、`subtitle`、`version`）與 `build.exe_name`。
* **macOS M 系列設定**：編輯 `macos`（`title`、`subtitle`、`app_name`、`bundle_id`）與 `app.version`。

### Windows（Intel GPU 單一執行檔 `.exe`）

1. **本機一鍵打包 `.exe`**：
   ```powershell
   .\build_exe.ps1
   # 若套件皆已安裝，可加 -SkipInstall 加速重新打包：
   .\build_exe.ps1 -SkipInstall
   ```
   產出位置：`dist\<exe_name>.exe`。
2. **本機一鍵發布 GitHub Release**：編輯 [RELEASE_NOTES.md](RELEASE_NOTES.md) 後執行：
   ```powershell
   .\publish_release.ps1
   # 可選 -Draft 先建立草稿，或 -Rebuild -SkipInstall 先重打包再發布
   ```

### macOS Apple Silicon（M1 / M2 / M3 / M4 獨立應用程式 `.app` / `.zip`）

1. **本機一鍵打包 `.app` 與發布用 `.zip`**：
   ```bash
   chmod +x build_macos_app.sh publish_release_macos.sh
   ./build_macos_app.sh
   # 若套件皆已安裝，可加 --skip-install 加速重新打包：
   ./build_macos_app.sh --skip-install
   ```
   產出位置：`dist/<app_name>.app` 與 `dist/<app_name>-macOS-arm64.zip`。
2. **本機一鍵發布 GitHub Release**（需先安裝並登入 `gh`：`brew install gh && gh auth login`）：
   ```bash
   ./publish_release_macos.sh
   # 可選 --draft 先建立草稿，或 --rebuild --skip-install 先重打包再發布
   ```
   *(若同版本 Tag 已先由 Windows 建立 Release，腳本會自動將 macOS `.zip` 附加到同一個 Release 底下。)*

完整打包選項（包含 Windows `--onedir` 資料夾版、macOS Gatekeeper 提醒與 GitHub Actions 手動建置）請參考 [docs/packaging-guide.md](docs/packaging-guide.md)。

---

## 常見問題與排除（Troubleshooting）

1. **執行 `.ps1` 腳本時出現中文亂碼或 `UnexpectedToken` 錯誤**
   * Windows PowerShell 5.1 讀取無 BOM 的 UTF-8 `.ps1` 會誤判為 Big5。請將該 `.ps1` 存為 **UTF-8 with BOM**，詳見 [docs/utf8-bom-notes.md](docs/utf8-bom-notes.md)。
2. **出現 `TypeError: open() got an unexpected keyword argument 'metadata_errors'`**
   * `av`（PyAV）19.x 移除了該參數，請執行 `pip install "av<19"` 降級至 18.x。
3. **安裝時出現 `ERROR: Failed to build 'av'`**
   * 虛擬環境使用了非 Python 3.12 版本，請執行 `. .\setup_venv.ps1 -Force` 重建虛擬環境。
4. **Intel GPU 首次執行卡在載入畫面 1～3 分鐘**
   * 正常現象，OpenVINO 首次需編譯 GPU 計算圖並寫入 `ov_cache`，之後會快速啟動。
   * 執行時可在「工作管理員 > 效能 > GPU」切換圖表為 `Compute_0` 或 `3D` 確認 GPU 使用率；若系統為 16GB RAM，建議關閉多餘瀏覽器分頁或改選 `medium` / `small` 模型。
5. **NVIDIA 模式出現 `cublas64_12.dll` 或 `cudnn_ops64_9.dll` 找不到**
   * 請確認已安裝 `pip install nvidia-cublas-cu12 nvidia-cudnn-cu12` 並更新 NVIDIA 驅動至支援 CUDA 12。
6. **單純簡轉繁、不要轉換台灣慣用詞（例如保留「視頻」）**
   * 將繁簡轉換模式由 `s2twp` 改為 `s2tw` 或 `s2t`。