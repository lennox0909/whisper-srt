# 命令列（CLI）常用轉錄範例

以下指令皆假設已於專案根目錄啟用 Python 3.12 虛擬環境（`. .\setup_venv.ps1`）。

---

## 1. Intel GPU（OpenVINO GenAI）— `mp4_to_srt_intel_gpu.py`

支援直接傳入**單一 `.mp4` 檔案**或**整個資料夾**（模型只載入 GPU 一次）：

```powershell
# 轉換單一影片（預設 large-v3-turbo、GPU、s2twp 台灣繁體、每段最多 20 字）
python mp4_to_srt_intel_gpu.py "D:\Videos\我的影片.mp4"

# 批次轉換整個資料夾內所有 .mp4
python mp4_to_srt_intel_gpu.py "D:\Videos"

# 記憶體吃緊時改用 small 或 medium 模型
python mp4_to_srt_intel_gpu.py "D:\Videos" --model small

# 自訂每段字數上限（設為 0 則不自動分段）
python mp4_to_srt_intel_gpu.py "D:\Videos\我的影片.mp4" --max-chars 16

# 僅做標準簡轉繁，不轉換台灣慣用詞
python mp4_to_srt_intel_gpu.py "D:\Videos\我的影片.mp4" --opencc s2tw
```

---

## 2. NVIDIA GPU / 純 CPU（faster-whisper）— `mp4_to_srt.py`

```powershell
# NVIDIA 獨立顯卡（預設 CUDA + large-v3-turbo）
python mp4_to_srt.py "D:\Videos\我的影片.mp4"

# 純 CPU 執行（建議使用 medium 或 small 模型）
python mp4_to_srt.py "D:\Videos\我的影片.mp4" --device cpu --model medium

# NVIDIA 顯存不足時降低精度
python mp4_to_srt.py "D:\Videos\我的影片.mp4" --compute-type int8_float16 --model medium
```

### PowerShell 批次轉換整個資料夾（`mp4_to_srt.py`）

```powershell
# NVIDIA GPU 批次轉換
Get-ChildItem "D:\Videos\*.mp4" | ForEach-Object {
    python mp4_to_srt.py $_.FullName
}

# 純 CPU 批次轉換
Get-ChildItem "D:\Videos\*.mp4" | ForEach-Object {
    python mp4_to_srt.py $_.FullName --device cpu --model medium
}
```

---

## 3. macOS Apple Silicon（MLX GPU）— `mp4_to_srt_mlx.py`

```bash
# 轉換單一影片（預設 large-v3-turbo、s2twp 台灣繁體、每段最多 20 字）
python mp4_to_srt_mlx.py "/Users/你的名稱/Movies/我的影片.mp4"

# 批次轉換整個資料夾內的所有支援影音檔
python mp4_to_srt_mlx.py "/Users/你的名稱/Movies"

# 包含子資料夾並指定輸出資料夾
python mp4_to_srt_mlx.py "/Users/你的名稱/Movies" --recursive --output-dir "/Users/你的名稱/Desktop/srt"

# 8GB 記憶體 Mac 改用 small 模型
python mp4_to_srt_mlx.py "/Users/你的名稱/Movies" --model small
```

轉換完成後，`.srt` 字幕檔會自動儲存在與原影片相同的資料夾與檔名位置（或 `--output-dir` 指定的路徑）。
