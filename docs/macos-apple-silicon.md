# macOS Apple Silicon（M1 / M2 / M3 / M4）執行指南

Windows 版的 `openvino-genai` 與 `faster-whisper` 底層皆不支援 Apple Silicon GPU（Metal）。為充分發揮 M 系列晶片的 **GPU 與統一記憶體（Unified Memory）** 加速效能，本專案為 macOS 額外提供基於 Apple 官方 **`mlx-whisper`** 框架的專用核心、命令列與圖形介面程式：

* `whisper_mlx_core.py`：Apple Silicon 原生 MLX 推論核心（透過 `PyAV` 直接解碼影音檔，**免安裝 FFmpeg**）。
* `mp4_to_srt_mlx.py`：命令列版（支援單檔、整個資料夾與遞迴掃描）。
* `mp4_to_srt_mlx_gui.py`：圖形介面版（支援從 Finder 直接拖曳檔案／資料夾）。

---

## 步驟一：安裝 Python 3.12 與 Tk 支援（Homebrew）

請先確認終端機以原生 **`arm64`** 模式執行（輸入 `uname -m` 應顯示 `arm64`，而非 `x86_64`）。

```bash
brew install python@3.12 python-tk@3.12
```

> 若尚未安裝 Homebrew，可先至 [brew.sh](https://brew.sh/) 安裝。若只需命令列版不需圖形介面，可省略 `python-tk@3.12`。

---

## 步驟二：一鍵建立虛擬環境並安裝 MLX 套件

在專案根目錄執行：

```bash
chmod +x setup_venv_macos.sh
./setup_venv_macos.sh
```

腳本會自動偵測 Python 3.12、建立 `venv/` 並安裝 `requirements-macos-mlx.txt`（包含 `mlx-whisper`、`av<19`、`opencc-python-reimplemented`、`tkinterdnd2` 等）。

*(若需清除舊虛擬環境重建，執行 `./setup_venv_macos.sh --force`。)*

---

## 步驟三：啟動圖形介面或命令列轉錄

先啟用虛擬環境：

```bash
source venv/bin/activate
```

### 1. 啟動圖形介面（GUI）

```bash
python mp4_to_srt_mlx_gui.py
```

* 可直接從 **Finder** 拖曳單一／多個影片、音訊或整個資料夾至清單區。
* 完成後點擊「在 Finder 開啟輸出資料夾」即可檢視產出的 `.srt` 字幕。

### 2. 使用命令列（CLI）

```bash
# 轉換單一影片（預設 large-v3-turbo、台灣繁體 s2twp、每段最多 20 字）
python mp4_to_srt_mlx.py "/Users/你的名稱/Movies/測試影片.mp4"

# 批次轉換整個資料夾內的所有影音檔
python mp4_to_srt_mlx.py "/Users/你的名稱/Movies/課程影片"

# 包含子資料夾，並指定輸出到特定資料夾
python mp4_to_srt_mlx.py "/Users/你的名稱/Movies/課程影片" --recursive --output-dir "/Users/你的名稱/Desktop/srt"

# 8GB 記憶體 Mac 建議改用 small 或 medium 模型
python mp4_to_srt_mlx.py "/Users/你的名稱/Movies/測試影片.mp4" --model small
```

---

## M 系列晶片模型選擇建議

| Mac 統一記憶體 | 建議模型 | Hugging Face MLX 模型 | 說明 |
| --- | --- | --- | --- |
| **8 GB RAM** | `small` / `medium` | `mlx-community/whisper-small-mlx`<br>`mlx-community/whisper-medium-mlx` | 記憶體充裕、不易觸發 swap |
| **16 GB RAM** | `large-v3-turbo`（預設） | `mlx-community/whisper-large-v3-turbo` | 速度與繁體中文準確度最佳平衡 |
| **24 GB+ RAM** | `large-v3-turbo` / `large-v3` | `mlx-community/whisper-large-v3-mlx` | 可流暢執行最高精度 `large-v3` |

> 首次執行指定模型時會自動從 Hugging Face 下載權重至 `~/.cache/huggingface/hub`，之後離線即可直接使用。

---

## 步驟四（選用）：打包成 macOS 獨立應用程式（`.app`）與發布 Release

1. **自訂標題與 App 名稱**：編輯專案根目錄的 `app_config.yml` 中的 `macos` 區塊（`title`、`subtitle`、`app_name`、`bundle_id`）與 `app.version`。
2. **一鍵打包 `.app` 與 `.zip`**：
   ```bash
   chmod +x build_macos_app.sh publish_release_macos.sh
   ./build_macos_app.sh
   # 若套件皆已安裝，可加 --skip-install 加速重新打包：
   ./build_macos_app.sh --skip-install
   ```
   產出位置：`dist/<app_name>.app` 與 `dist/<app_name>-macOS-arm64.zip`。
3. **一鍵發布至 GitHub Release**（需先安裝並登入 `gh`：`brew install gh && gh auth login`）：
   ```bash
   ./publish_release_macos.sh
   # 可選 --draft 先建立草稿，或 --rebuild --skip-install 先重打包再發布
   ```
   若同版本 Tag（例如 `v1.0.0`）已由 Windows 端建立 Release，腳本會自動將 macOS `.zip` 附加到同一個 Release 頁面上。

更多細節請見 [docs/packaging-guide.md](packaging-guide.md)。

---

## 常見問題與排除

1. **執行 `mp4_to_srt_mlx_gui.py` 出現 `ModuleNotFoundError: No module named '_tkinter'`**
   * 請執行 `brew install python-tk@3.12`，並用 `./setup_venv_macos.sh --force` 重建虛擬環境。
2. **安裝 `mlx` 或執行時出現架構不相容錯誤**
   * 請在終端機執行 `uname -m`；若顯示 `x86_64`，代表終端機開到了 Rosetta 2 模式。請在「終端機.app」右鍵「取得資訊」取消勾選「使用 Rosetta 開啟」後重開終端機。
3. **不想使用 MLX、想改用純 CPU 的 `faster-whisper`**
   * 可直接安裝 `pip install faster-whisper "av<19" opencc-python-reimplemented`，並執行：
     ```bash
     python mp4_to_srt.py "/path/to/video.mp4" --device cpu --model medium
     ```
