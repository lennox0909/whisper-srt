# macOS Apple Silicon（M1 / M2 / M3 / M4）執行與打包指南

macOS 版本**預設使用 macOS 作業系統內建的語音辨識模型（Apple `Speech.framework`）**，直接調用 Apple Silicon 的 Neural Engine 在本機離線辨識：

* **免下載 Whisper 權重檔**（不佔用數 GB 硬碟空間，也不用連 Hugging Face）。
* **原生輸出台灣繁體中文（`zh-TW`）與自動標點**，內建靜音點智慧分段（自動避開 `SFSpeechRecognizer` 1 分鐘上限，長影片也能連續輸出精準時間軸）。
* **透過 `PyAV` 直接解碼影音檔，免額外安裝 FFmpeg**。
* 若有特殊需求想改用 OpenAI Whisper 模型，專案也一併保留可選的 **Apple Silicon MLX Whisper** 版本（`mp4_to_srt_mlx_gui.py` / `mp4_to_srt_mlx.py`）。

---

## 步驟一：啟用 macOS 內建離線語音語言包（一次性設定）

1. 開啟 **系統設定 → 鍵盤 → 聽寫**，開啟「聽寫」，並確認語言已勾選 **中文（台灣）**（macOS 會自動在背景下載系統內建離線模型）。
2. 首次執行程式時，macOS 會跳出「語音辨識」權限詢問，請點選 **允許**（若曾拒絕，請至 **系統設定 → 隱私權與安全性 → 語音辨識** 重新開啟）。

---

## 步驟二：安裝前置工具並建立虛擬環境

請先確認終端機為原生 `arm64`（輸入 `uname -m` 應顯示 `arm64`）：

```bash
# 安裝 Xcode Command Line Tools（提供 swiftc 編譯 macos_speech_helper）
xcode-select --install

# 安裝 Python 3.12 與 Tk 圖形介面支援
brew install python@3.12 python-tk@3.12

# 一鍵編譯 macos_speech_helper、建立 venv 並安裝精簡相依套件
chmod +x setup_venv_macos.sh build_macos_app.sh publish_release_macos.sh
./setup_venv_macos.sh
```

---

## 步驟三：啟動圖形介面或命令列轉錄

先啟用虛擬環境：

```bash
source venv/bin/activate
```

### 1. 啟動圖形介面（GUI，預設系統內建模型）

```bash
python mp4_to_srt_macos_gui.py
```

* 支援直接從 **Finder** 拖曳單一／多個影片、音訊或整個資料夾至清單區。
* 預設語系為 **`zh-TW`（繁體中文台灣）** 且勾選 **「強制本機離線辨識」**，音訊完全不外傳。

### 2. 使用命令列（CLI，系統內建模型）

```bash
# 轉換單一影片（預設 zh-TW 離線模型、每段最多 20 字）
python mp4_to_srt_macos.py "/Users/你的名稱/Movies/測試影片.mp4"

# 批次轉換整個資料夾（含子資料夾）並指定輸出資料夾
python mp4_to_srt_macos.py "/Users/你的名稱/Movies/課程影片" --recursive --output-dir "/Users/你的名稱/Desktop/srt"

# 辨識英文或日文影片
python mp4_to_srt_macos.py "/Users/你的名稱/Movies/talk.mp4" --locale en-US
python mp4_to_srt_macos.py "/Users/你的名稱/Movies/jp.mp4" --locale ja-JP
```

---

## 步驟四：自訂標題、打包獨立 `.app` 與發布 GitHub Release

1. **自訂標題與 App 名稱**：編輯專案根目錄的 `app_config.yml` 中的 `macos` 區塊（`title`、`subtitle`、`app_name`、`bundle_id`）與 `app.version`。
2. **一鍵打包 `.app` 與發布用 `.zip`**：
   ```bash
   ./build_macos_app.sh
   # 若套件皆已安裝，可加 --skip-install 加速重新打包：
   ./build_macos_app.sh --skip-install
   ```
   產出位置：`dist/<app_name>.app`（已內嵌 `macos_speech_helper` 與 `NSSpeechRecognitionUsageDescription` 權限宣告）與 `dist/<app_name>-macOS-arm64.zip`。
3. **一鍵發布至 GitHub Release**（需先 `brew install gh && gh auth login`）：
   ```bash
   ./publish_release_macos.sh
   # 可選 --draft 先建立草稿，或 --rebuild --skip-install 先重打包再發布
   ```
   若同版本 Tag（例如 `v1.0.0`）已由 Windows 端建立 Release，腳本會自動將 macOS `.zip` 附加到同一個 Release 頁面下。

---

## 進階選用：改用 Apple Silicon MLX Whisper 模型

若你的影片含大量專業術語或需要多語自動偵測，可選用 `mlx-whisper`：

```bash
./setup_venv_macos.sh --mlx
source venv/bin/activate
python mp4_to_srt_mlx_gui.py          # GUI 版
python mp4_to_srt_mlx.py "video.mp4"  # CLI 版
./build_macos_app.sh --mlx            # 打包 MLX 版 .app
```

---

## 常見問題與排除

1. **提示「語系 zh-TW 尚未啟用本機離線模型」**
   * 請至 **系統設定 → 鍵盤 → 聽寫** 開啟聽寫並確認已勾選 **中文（台灣）**；或在 GUI 取消勾選「強制本機離線辨識」（CLI 加上 `--allow-cloud`）。
2. **提示「未取得 macOS 語音辨識權限」**
   * 請至 **系統設定 → 隱私權與安全性 → 語音辨識** 勾選允許「終端機」或打包後的 `.app`。
3. **出現 `ModuleNotFoundError: No module named '_tkinter'`**
   * 請執行 `brew install python-tk@3.12`，並用 `./setup_venv_macos.sh --force` 重建虛擬環境。
4. **其他 Mac 下載 `.zip` 解壓縮後開啟 `.app` 出現 Gatekeeper 警示**
   * 請在終端機執行一次 `xattr -cr /路徑/<app_name>.app` 後再雙擊開啟。
