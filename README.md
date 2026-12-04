# Windows 使用 faster-whisper 將 MP4 轉為繁體中文 SRT 字幕完整指南

`faster-whisper` 是 OpenAI Whisper 的高速重寫版本（基於 CTranslate2），轉錄速度最快可達原版的 4 倍且記憶體佔用更低。此外，它內建 `PyAV` 解碼器，**可以直接讀取 `.mp4` 影片，不需要額外安裝 FFmpeg**。

> **硬體加速對應說明**：
>
> * **有 NVIDIA 獨立顯卡**：直接使用 `faster-whisper`（CUDA 加速），速度最快。
> * **只有 Intel 內顯（如 UHD Graphics 770 / Iris Xe）或 Intel Arc 顯卡**：`faster-whisper` 底層不支援 Intel GPU，若要啟用 Intel GPU 加速，請完成步驟一～三後，直接參考 [**步驟六：Intel GPU 加速方案（OpenVINO GenAI）**](#步驟六選用intel-gpu內顯--arc加速方案openvino-genai)。
> * **純 CPU 執行**：直接使用 `faster-whisper` 的 `--device cpu` 模式即可。

---

## 步驟一：安裝相容的 Python 3.12（可與現有版本並存）

`faster-whisper` 目前與過新的 Python 版本（如 Python 3.14 / 3.15）不相容，安裝時會發生 `av` 套件編譯失敗的錯誤。

> **注意**：如果你的電腦已經安裝了 Python 3.15 或其他版本，**不需要移除它**！Windows 支援多個 Python 版本並存，只要直接加裝 Python 3.12 即可。

1. 開啟 PowerShell（若目前在 `(venv)` 虛擬環境中，請先輸入 `deactivate` 退出），執行以下指令安裝 Python 3.12：

```powershell
winget install Python.Python.3.12
```

*(或者到 [Python 官網](https://www.python.org/downloads/windows/) 下載 Python 3.12 安裝檔，安裝時記得勾選 **`Add python.exe to PATH`**。)*

2. 安裝完成後，**請關閉並重新開啟一個新的 PowerShell 視窗（或重啟 VS Code）**，輸入以下指令確認 Python 3.12 已就緒：

```powershell
py -3.12 --version
```

確認畫面顯示 `Python 3.12.x` 後，即可進入下一步。

---

## 步驟二：建立工作資料夾與 Python 3.12 虛擬環境

你可以選擇 **方法 A（VS Code 自動化腳本，推薦）**，或是 **方法 B（手動執行指令）**。

### 方法 A：VS Code 自動化腳本（推薦，一次設定、日後自動啟用）

這個腳本會自動檢查 Python 3.12、清除版本錯誤的舊 `venv` 並重建、自動產生 `.vscode/settings.json`（讓 VS Code 日後每次開啟終端機都自動啟用 `(venv)`），同時在目前視窗直接啟用虛擬環境。

1. 先用 VS Code 開啟工作資料夾（例如 `C:\whisper-srt`，若尚未建立請先新增該資料夾）。
2. 在資料夾根目錄新增檔案 **`setup_venv.ps1`**，貼上以下內容並存檔：

```powershell
param(
    [switch]$Force
)

$ErrorActionPreference = "Stop"

# 1. 確認系統已安裝 Python 3.12
try {
    $pyVer = & py -3.12 --version 2>&1
    Write-Host "偵測到 $pyVer" -ForegroundColor Green
} catch {
    Write-Error "找不到 Python 3.12，請先執行：winget install Python.Python.3.12，並重新開啟 VS Code。"
    return
}

# 2. 檢查現有 venv 是否為 Python 3.12，否則自動重建
$needCreate = $true
$venvDir = Join-Path $PSScriptRoot "venv"
$venvPython = Join-Path $venvDir "Scripts\python.exe"

if ((Test-Path $venvPython) -and (-not $Force)) {
    $existingVer = & $venvPython --version 2>&1
    if ($existingVer -match "Python 3\.12") {
        Write-Host "現有的虛擬環境已是 $existingVer，略過重建。" -ForegroundColor Cyan
        $needCreate = $false
    } else {
        Write-Host "偵測到舊虛擬環境版本為 $existingVer（非 3.12），將清除重建..." -ForegroundColor Yellow
    }
}

if ($needCreate) {
    if (Test-Path $venvDir) {
        Remove-Item -Recurse -Force $venvDir
    }
    Write-Host "正在使用 Python 3.12 建立虛擬環境..." -ForegroundColor Cyan
    & py -3.12 -m venv $venvDir
}

# 3. 自動產生／更新 .vscode/settings.json，讓 VS Code 自動套用此 Python 3.12 虛擬環境
$vscodeDir = Join-Path $PSScriptRoot ".vscode"
if (-not (Test-Path $vscodeDir)) {
    New-Item -ItemType Directory -Path $vscodeDir | Out-Null
}

$settingsPath = Join-Path $vscodeDir "settings.json"
$settingsObj = [ordered]@{}
if (Test-Path $settingsPath) {
    try {
        $existingJson = Get-Content $settingsPath -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($prop in $existingJson.PSObject.Properties) {
            $settingsObj[$prop.Name] = $prop.Value
        }
    } catch {
        Write-Host "既有的 settings.json 格式異常，將重新建立。" -ForegroundColor Yellow
    }
}

$settingsObj["python.defaultInterpreterPath"] = '${workspaceFolder}\venv\Scripts\python.exe'
$settingsObj["python.terminal.activateEnvironment"] = $true

$settingsObj | ConvertTo-Json -Depth 5 | Set-Content -Path $settingsPath -Encoding UTF8
Write-Host "已更新 VS Code 設定：$settingsPath" -ForegroundColor Green

# 4. 啟用虛擬環境
$activateScript = Join-Path $venvDir "Scripts\Activate.ps1"
. $activateScript

Write-Host "虛擬環境已啟用！目前 Python 版本：$(python --version)" -ForegroundColor Green
```

> **⚠️ 檔案編碼注意事項（Windows PowerShell 5.1 必看）**
>
> 由於 `setup_venv.ps1` 內含中文字元，**必須存為「含 BOM 的 UTF-8（UTF-8 with BOM）」**，否則 Windows 內建的 PowerShell 5.1 會誤以系統預設 Big5 編碼讀取，導致中文變亂碼並引發 `UnexpectedToken` 或「字串遺漏結尾字元」等語法錯誤。
>
> * **VS Code 轉換方式**：開啟 `setup_venv.ps1` → 點擊右下角狀態列的 **`UTF-8`** → 選擇 **透過編碼儲存（Save with Encoding）** → 選擇 **含 BOM 的 UTF-8（UTF-8 with BOM）** 並按 `Ctrl + S` 存檔。
> * **PowerShell 一行指令轉檔**：在終端機直接執行以下指令加上 BOM 標記：
>
> ```powershell
> $c = Get-Content -Path .\setup_venv.ps1 -Raw -Encoding UTF8; [System.IO.File]::WriteAllText("$PWD\setup_venv.ps1", $c, [System.Text.UTF8Encoding]::new($true))
> ```

3. 在 VS Code 按 `` Ctrl + ` `` 開啟內建終端機（PowerShell），輸入以下指令執行（**注意最前面有一個點加空白 `. `**，這樣才能讓虛擬環境保留在目前的終端機中）：

```powershell
. .\setup_venv.ps1
```

*(若未來想強制刪除並重建乾淨的 `venv`，可執行 `. .\setup_venv.ps1 -Force`。)*

> **VS Code 自動化小技巧**：
>
> * 只要 VS Code 有安裝微軟官方的 **Python 擴充套件（`ms-python.python`）**，腳本自動產生的 `.vscode/settings.json` 會讓你在之後每次開啟專案資料夾並打開新終端機時，**自動進入 `(venv)`**，不需要再手動執行 `Activate.ps1`。
> * 若第一次執行出現權限錯誤（無法載入指令碼），請先執行一次以下指令再重跑：
>
> ```powershell
> Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
> ```

### 方法 B：手動執行指令

如果你習慣在一般 PowerShell 視窗手動操作，依序執行以下指令即可：

```powershell
# 1. 建立並進入工作資料夾
mkdir C:\whisper-srt -Force
cd C:\whisper-srt

# 2. 若先前曾建立過舊的虛擬環境，先將其清除
if (Test-Path venv) { Remove-Item -Recurse -Force venv }

# 3. 指定使用 Python 3.12 建立並啟用虛擬環境
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1

# 4. 確認虛擬環境內的 Python 版本（必須顯示 Python 3.12.x）
python --version
```

---

## 步驟三：安裝核心套件與 GPU 加速（選配）

確認 PowerShell 提示字元最前方已出現 `(venv)` 且 `python --version` 為 `3.12.x` 後，執行安裝：

*(若你已建立 [**步驟七的 `requirements.txt`**](#1-建立-requirementstxt一鍵還原環境用)，也可以直接執行 `pip install -r requirements.txt` 一次裝完。)*

### 1. 安裝核心套件（必裝）

> **注意**：由於 `av`（PyAV）19.0 以上版本移除了 `metadata_errors` 參數，會導致 `faster-whisper 1.2.1` 解碼音訊時報錯，因此這裡一併鎖定 `"av<19"`。

```powershell
pip install faster-whisper "av<19" opencc-python-reimplemented
```

### 2. 安裝 NVIDIA 顯卡加速套件（僅限 NVIDIA 獨顯）

`faster-whisper` 需要 CUDA 12 的 cuBLAS 與 cuDNN 9。在 Windows 上直接透過 `pip` 安裝最省事，不需手動設定系統環境變數：

```powershell
pip install nvidia-cublas-cu12 nvidia-cudnn-cu12
```

*(如果電腦沒有 NVIDIA 獨立顯卡，跳過這一行即可。若要使用 **Intel GPU**，請見步驟六安裝 `openvino-genai`。)*

---

## 步驟四：建立轉換腳本 `mp4_to_srt.py`（NVIDIA GPU / CPU 用）

在工作資料夾中，新增或覆蓋 **`mp4_to_srt.py`**（存檔編碼請選 **UTF-8**）。
此版本已內建 **詞級時間軸自動斷句（`word_timestamps=True`）**，會優先在標點符號處切分，並確保每段字幕不超過 `--max-chars`（預設 20 字）：

```python
import argparse
import math
import os
import re
import sys
from pathlib import Path

# 關閉 Hugging Face 在 Windows 上的符號連結警告
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

PUNCTUATIONS = set("，。！？；：、,!?;:")


def setup_nvidia_dll_paths():
    """自動將 pip 安裝的 NVIDIA cuBLAS / cuDNN DLL 加入系統路徑，解決 Windows 找不到 DLL 的問題"""
    if sys.platform != "win32":
        return
    try:
        import nvidia.cublas
        import nvidia.cudnn

        dll_dirs = [
            Path(nvidia.cublas.__file__).parent / "bin",
            Path(nvidia.cudnn.__file__).parent / "bin",
        ]
        for d in dll_dirs:
            if d.exists():
                os.add_dll_directory(str(d))
                os.environ["PATH"] = str(d) + os.pathsep + os.environ.get("PATH", "")
    except ImportError:
        pass


def format_timestamp(seconds: float) -> str:
    """將秒數轉換為 SRT 標準時間格式 (HH:MM:SS,mmm)"""
    seconds = max(0.0, seconds)
    total_ms = round(seconds * 1000)
    hours = total_ms // 3_600_000
    total_ms %= 3_600_000
    minutes = total_ms // 60_000
    total_ms %= 60_000
    secs = total_ms // 1_000
    millis = total_ms % 1_000
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def split_long_text(text: str, max_chars: int) -> list[str]:
    """將過長且無標點的句子平均切分，同時避免切斷英文單字"""
    text = text.strip()
    if max_chars <= 0 or len(text) <= max_chars:
        return [text] if text else []

    num_parts = math.ceil(len(text) / max_chars)
    target_len = math.ceil(len(text) / num_parts)
    tokens = re.findall(r"[A-Za-z0-9_.\-+]+|\s+|.", text)

    parts = []
    buf = ""
    for tok in tokens:
        if buf and len(buf) + len(tok) > target_len and len(parts) < num_parts - 1:
            parts.append(buf.strip())
            buf = tok.lstrip()
        else:
            buf += tok
    if buf.strip():
        parts.append(buf.strip())
    return parts


def split_proportional(text: str, start: float, end: float, max_chars: int) -> list[tuple[float, float, str]]:
    """依標點與字數切分文字，並按字數比例分配時間軸"""
    text = text.strip()
    if not text:
        return []
    if max_chars <= 0 or len(text) <= max_chars:
        return [(start, end, text)]

    # 依標點符號切分並將標點保留在該句尾端
    raw_pieces = re.split(r"([，。！？；：、,!?;:])", text)
    phrases = []
    for piece in raw_pieces:
        if not piece:
            continue
        if piece in PUNCTUATIONS and phrases:
            phrases[-1] += piece
        else:
            stripped = piece.strip()
            if stripped:
                phrases.append(stripped)

    # 合併過短相鄰片段，並拆開超過上限的長片段
    chunks = []
    for p in phrases:
        if chunks and len(chunks[-1]) + len(p) <= max_chars:
            chunks[-1] += p
        elif len(p) > max_chars:
            chunks.extend(split_long_text(p, max_chars))
        else:
            chunks.append(p)

    total_len = sum(len(c) for c in chunks)
    duration = max(0.0, end - start)
    results = []
    curr_t = start
    for i, c in enumerate(chunks):
        next_t = end if i == len(chunks) - 1 else curr_t + duration * (len(c) / total_len)
        results.append((curr_t, next_t, c))
        curr_t = next_t
    return results


def split_segment_by_words(segment, max_chars: int) -> list[tuple[float, float, str]]:
    """優先使用 faster-whisper 的詞級時間軸精準斷句"""
    if max_chars <= 0:
        return [(segment.start, segment.end, segment.text.strip())]

    words = getattr(segment, "words", None)
    if not words:
        return split_proportional(segment.text, segment.start, segment.end, max_chars)

    raw_chunks = []
    buf_text = ""
    buf_start = None
    buf_end = None
    min_break_len = max(6, max_chars // 3)

    for w in words:
        w_text = w.word
        if not w_text:
            continue

        if buf_text and len(buf_text.strip()) + len(w_text.strip()) > max_chars:
            raw_chunks.append((buf_start, buf_end, buf_text.strip()))
            buf_text = ""
            buf_start = None

        if buf_start is None:
            buf_start = w.start
        buf_text += w_text
        buf_end = w.end

        # 遇到標點符號且目前字數達一定長度時，直接斷句
        if w_text.strip() and w_text.strip()[-1] in PUNCTUATIONS and len(buf_text.strip()) >= min_break_len:
            raw_chunks.append((buf_start, buf_end, buf_text.strip()))
            buf_text = ""
            buf_start = None

    if buf_text.strip():
        raw_chunks.append((buf_start, buf_end, buf_text.strip()))

    # 最後檢查：避免單一詞過長仍超過 max_chars
    final_chunks = []
    for st, ed, txt in raw_chunks:
        if len(txt) > max_chars:
            final_chunks.extend(split_proportional(txt, st, ed, max_chars))
        else:
            final_chunks.append((st, ed, txt))
    return final_chunks


def transcribe_to_srt(
    input_path: str,
    model_size: str = "large-v3-turbo",
    device: str = "cuda",
    compute_type: str = "auto",
    opencc_mode: str = "s2twp",
    max_chars: int = 20,
):
    setup_nvidia_dll_paths()

    from faster_whisper import WhisperModel
    from opencc import OpenCC

    video_path = Path(input_path)
    if not video_path.exists():
        print(f"錯誤：找不到檔案 -> {video_path}")
        sys.exit(1)

    srt_path = video_path.with_suffix(".srt")

    # 根據裝置自動決定最佳運算精度
    if compute_type == "auto":
        compute_type = "float16" if device == "cuda" else "int8"

    print(f"正在載入模型：{model_size} (裝置: {device}, 精度: {compute_type})...")
    print("（首次使用會自動下載模型檔案，請耐心等候）")
    model = WhisperModel(model_size, device=device, compute_type=compute_type)

    cc = OpenCC(opencc_mode) if opencc_mode != "none" else None

    print(f"開始轉錄：{video_path.name}（每行字數上限：{max_chars if max_chars > 0 else '不限'}）")
    segments, info = model.transcribe(
        str(video_path),
        language="zh",
        initial_prompt="以下是繁體中文的句子。",
        beam_size=5,
        vad_filter=True,  # 啟用語音活動偵測，過濾靜音片段避免字幕幻覺
        vad_parameters=dict(min_silence_duration_ms=500),
        word_timestamps=(max_chars > 0),  # 啟用詞級時間軸以精準斷句
    )

    print(f"偵測語言：{info.language} (信心度: {info.language_probability:.2%})")

    srt_idx = 1
    with open(srt_path, "w", encoding="utf-8") as f:
        for segment in segments:
            sub_chunks = split_segment_by_words(segment, max_chars)
            for st, ed, text in sub_chunks:
                if cc:
                    text = cc.convert(text)

                start_time = format_timestamp(st)
                end_time = format_timestamp(ed)

                # 寫入 SRT 格式
                f.write(f"{srt_idx}\n{start_time} --> {end_time}\n{text}\n\n")
                print(f"[{start_time} --> {end_time}] {text}")
                srt_idx += 1

    print(f"\n轉換完成！SRT 字幕已儲存至：{srt_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="使用 faster-whisper 將 MP4 轉為繁體中文 SRT 字幕")
    parser.add_argument("input", help="輸入的 MP4 影片路徑")
    parser.add_argument(
        "--model",
        default="large-v3-turbo",
        help="模型名稱，推薦 large-v3-turbo (快又準) 或 large-v3 (最準)，CPU 可選 medium 或 small",
    )
    parser.add_argument(
        "--device",
        default="cuda",
        choices=["cuda", "cpu"],
        help="運算裝置：有 NVIDIA 顯卡用 cuda，無獨顯用 cpu",
    )
    parser.add_argument(
        "--compute-type",
        default="auto",
        help="運算精度：auto / float16 / int8_float16 / int8",
    )
    parser.add_argument(
        "--opencc",
        default="s2twp",
        choices=["s2twp", "s2tw", "s2t", "none"],
        help="繁簡轉換模式：s2twp(台灣繁體+慣用詞)、s2tw(台灣繁體)、s2t(標準繁體)、none(不轉換)",
    )
    parser.add_argument(
        "--max-chars",
        type=int,
        default=20,
        help="每段字幕最大字數（預設 20，適合 YouTube 閱讀；設為 0 則不自動分段）",
    )

    args = parser.parse_args()
    transcribe_to_srt(
        input_path=args.input,
        model_size=args.model,
        device=args.device,
        compute_type=args.compute_type,
        opencc_mode=args.opencc,
        max_chars=args.max_chars,
    )
```

---

## 步驟五：執行 MP4 轉繁體中文 SRT 指令（NVIDIA GPU / CPU）

確認終端機位於工作資料夾且虛擬環境已啟用（前方有 `(venv)`）。
*(若已執行過步驟二的 `setup_venv.ps1`，日後在 VS Code 開啟終端機即會自動啟用 `(venv)`；若在一般 PowerShell 則執行 `.\venv\Scripts\Activate.ps1`。)*

### 1. 有 NVIDIA 顯卡（GPU 加速，推薦）

```powershell
python mp4_to_srt.py "D:\Videos\我的影片.mp4"
```

* **自訂每行字幕長度**（預設 20 字，若想做成手機直式短影音可改為 12～15 字）：

```powershell
python mp4_to_srt.py "D:\Videos\我的影片.mp4" --max-chars 16
```

* **顯卡記憶體（VRAM）只有 4GB～6GB**：加上 `--compute-type int8_float16` 節省顯存：

```powershell
python mp4_to_srt.py "D:\Videos\我的影片.mp4" --compute-type int8_float16
```

* **追求最高辨識準確率**（速度稍慢）：改用 `large-v3` 模型：

```powershell
python mp4_to_srt.py "D:\Videos\我的影片.mp4" --model large-v3
```

### 2. 沒有 NVIDIA 顯卡（純 CPU 執行）

CPU 執行建議使用 `small` 或 `medium` 模型以兼顧速度與準確度：

```powershell
python mp4_to_srt.py "D:\Videos\我的影片.mp4" --device cpu --model medium
```

### 3. 批次轉換整個資料夾內的所有 MP4 影片

如果想一次把 `D:\Videos` 資料夾內所有的 `.mp4` 全部轉成 `.srt`，請依你的硬體選擇對應指令：

* **有 NVIDIA 顯卡（GPU 加速）**：

```powershell
Get-ChildItem "D:\Videos\*.mp4" | ForEach-Object {
    python mp4_to_srt.py $_.FullName
}
```

* **沒有 NVIDIA 顯卡（純 CPU 執行）**：

```powershell
Get-ChildItem "D:\Videos\*.mp4" | ForEach-Object {
    python mp4_to_srt.py $_.FullName --device cpu --model medium
}
```

*(若電腦 CPU 較舊或影片數量很多、想再跑快一點，可以把上面指令中的 `--model medium` 改為 `--model small`。)*

轉換完成後，`.srt` 字幕檔會自動儲存在**與原影片相同的資料夾與檔名**位置。

---

## 步驟六（選用）：Intel GPU（內顯 / Arc）加速方案（OpenVINO GenAI）

由於 `faster-whisper` 底層的 CTranslate2 **不支援 Intel GPU**（包含 Intel UHD Graphics 770、Iris Xe、Arc 顯卡），若要讓 Whisper 在 **Intel GPU** 上運算，需改用 Intel 官方的 **OpenVINO GenAI** 引擎。

此方案直接沿用你剛剛建立好的 `(venv)` 虛擬環境，不需重裝 Python 或 FFmpeg。

### 1. 安裝 Intel OpenVINO GenAI 套件

在 `(venv)` 虛擬環境中執行：

```powershell
pip install openvino-genai
```

### 2. 建立 Intel GPU 專用腳本 `mp4_to_srt_intel_gpu.py`

在工作資料夾中新增或覆蓋 **`mp4_to_srt_intel_gpu.py`**（UTF-8 編碼）。
這個腳本**支援直接傳入單一 MP4 檔案或整個資料夾**，同樣內建自動斷句功能（`--max-chars 20`），並依字數比例自動重新分配時間軸：

```python
import argparse
import math
import os
import re
import sys
from pathlib import Path

os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

PUNCTUATIONS = set("，。！？；：、,!?;:")

# Intel 官方預先轉換好的 OpenVINO INT8 模型（節省共用 GPU 記憶體，適合 UHD 770 等內顯）
MODEL_MAP = {
    "large-v3-turbo": "OpenVINO/whisper-large-v3-turbo-int8-ov",
    "medium": "OpenVINO/whisper-medium-int8-ov",
    "small": "OpenVINO/whisper-small-int8-ov",
}


def format_timestamp(seconds: float) -> str:
    """將秒數轉換為 SRT 標準時間格式 (HH:MM:SS,mmm)"""
    seconds = max(0.0, seconds)
    total_ms = round(seconds * 1000)
    hours = total_ms // 3_600_000
    total_ms %= 3_600_000
    minutes = total_ms // 60_000
    total_ms %= 60_000
    secs = total_ms // 1_000
    millis = total_ms % 1_000
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def split_long_text(text: str, max_chars: int) -> list[str]:
    """將過長且無標點的句子平均切分，同時避免切斷英文單字"""
    text = text.strip()
    if max_chars <= 0 or len(text) <= max_chars:
        return [text] if text else []

    num_parts = math.ceil(len(text) / max_chars)
    target_len = math.ceil(len(text) / num_parts)
    tokens = re.findall(r"[A-Za-z0-9_.\-+]+|\s+|.", text)

    parts = []
    buf = ""
    for tok in tokens:
        if buf and len(buf) + len(tok) > target_len and len(parts) < num_parts - 1:
            parts.append(buf.strip())
            buf = tok.lstrip()
        else:
            buf += tok
    if buf.strip():
        parts.append(buf.strip())
    return parts


def split_chunk_proportional(text: str, start: float, end: float, max_chars: int) -> list[tuple[float, float, str]]:
    """依標點與字數上限分段，並按字數比例分配時間軸"""
    text = text.strip()
    if not text:
        return []
    if max_chars <= 0 or len(text) <= max_chars:
        return [(start, end, text)]

    raw_pieces = re.split(r"([，。！？；：、,!?;:])", text)
    phrases = []
    for piece in raw_pieces:
        if not piece:
            continue
        if piece in PUNCTUATIONS and phrases:
            phrases[-1] += piece
        else:
            stripped = piece.strip()
            if stripped:
                phrases.append(stripped)

    chunks = []
    for p in phrases:
        if chunks and len(chunks[-1]) + len(p) <= max_chars:
            chunks[-1] += p
        elif len(p) > max_chars:
            chunks.extend(split_long_text(p, max_chars))
        else:
            chunks.append(p)

    total_len = sum(len(c) for c in chunks)
    duration = max(0.0, end - start)
    results = []
    curr_t = start
    for i, c in enumerate(chunks):
        next_t = end if i == len(chunks) - 1 else curr_t + duration * (len(c) / total_len)
        results.append((curr_t, next_t, c))
        curr_t = next_t
    return results


def main():
    parser = argparse.ArgumentParser(description="使用 Intel GPU (OpenVINO GenAI) 將 MP4 轉為繁體中文 SRT")
    parser.add_argument("input", help="輸入的 MP4 檔案路徑，或包含多個 MP4 的資料夾路徑")
    parser.add_argument(
        "--model",
        default="large-v3-turbo",
        choices=list(MODEL_MAP.keys()),
        help="模型選擇：large-v3-turbo (推薦，快又準)、medium、small",
    )
    parser.add_argument(
        "--device",
        default="GPU",
        choices=["GPU", "CPU", "AUTO"],
        help="OpenVINO 裝置：預設 GPU（使用 Intel 內顯 / Arc 顯卡）",
    )
    parser.add_argument(
        "--opencc",
        default="s2twp",
        choices=["s2twp", "s2tw", "s2t", "none"],
        help="繁簡轉換模式：s2twp(台灣繁體+慣用詞)、s2tw(台灣繁體)、s2t(標準繁體)、none(不轉換)",
    )
    parser.add_argument(
        "--max-chars",
        type=int,
        default=20,
        help="每段字幕最大字數（預設 20，適合 YouTube 閱讀；設為 0 則不自動分段）",
    )
    args = parser.parse_args()

    target = Path(args.input)
    if not target.exists():
        print(f"錯誤：找不到路徑 -> {target}")
        sys.exit(1)

    video_files = sorted(target.glob("*.mp4")) if target.is_dir() else [target]
    if not video_files:
        print(f"在資料夾中找不到任何 .mp4 檔案 -> {target}")
        sys.exit(1)

    import openvino_genai as ov_genai
    from faster_whisper.audio import decode_audio
    from huggingface_hub import snapshot_download
    from opencc import OpenCC

    repo_id = MODEL_MAP[args.model]
    print(f"正在準備 OpenVINO 模型：{repo_id}（首次執行會自動下載）...")
    model_dir = snapshot_download(repo_id=repo_id)

    cache_dir = Path("ov_cache")
    cache_dir.mkdir(exist_ok=True)

    print(f"正在載入模型至 Intel {args.device}...")
    print("（首次在 Intel GPU 編譯模型約需 1～3 分鐘，之後會讀取 ov_cache 秒速啟動）")
    pipe = ov_genai.WhisperPipeline(
        model_dir,
        device=args.device,
        CACHE_DIR=str(cache_dir),
    )

    cc = OpenCC(args.opencc) if args.opencc != "none" else None

    for file_idx, video_path in enumerate(video_files, start=1):
        print(f"\n[{file_idx}/{len(video_files)}] 開始解碼並轉錄：{video_path.name}")
        raw_speech = decode_audio(str(video_path), sampling_rate=16000)
        duration = len(raw_speech) / 16000.0

        result = pipe.generate(
            raw_speech.tolist(),
            language="<|zh|>",
            task="transcribe",
            return_timestamps=True,
        )

        srt_path = video_path.with_suffix(".srt")
        chunks = result.chunks or []

        srt_idx = 1
        with open(srt_path, "w", encoding="utf-8") as f:
            for chunk in chunks:
                start_ts = chunk.start_ts
                end_ts = duration if chunk.end_ts < 0 else chunk.end_ts
                text = chunk.text.strip()

                if cc:
                    text = cc.convert(text)

                sub_chunks = split_chunk_proportional(text, start_ts, end_ts, args.max_chars)
                for st, ed, sub_text in sub_chunks:
                    start_str = format_timestamp(st)
                    end_str = format_timestamp(ed)
                    f.write(f"{srt_idx}\n{start_str} --> {end_str}\n{sub_text}\n\n")
                    print(f"[{start_str} --> {end_str}] {sub_text}")
                    srt_idx += 1

        print(f"完成！已儲存至：{srt_path}")


if __name__ == "__main__":
    main()
```

### 3. 執行 Intel GPU 轉檔指令

* **轉換單一 MP4 影片**（預設每行最多 20 字）：

```powershell
python mp4_to_srt_intel_gpu.py "D:\Videos\我的影片.mp4"
```

* **自訂每行字數上限**（例如每行最多 16 字）：

```powershell
python mp4_to_srt_intel_gpu.py "D:\Videos\我的影片.mp4" --max-chars 16
```

* **批次轉換整個資料夾內的所有 MP4 影片**（直接給資料夾路徑即可，模型只載入 GPU 一次）：

```powershell
python mp4_to_srt_intel_gpu.py "D:\Videos"
```

* **記憶體吃緊時（例如 16GB RAM 同時開很多網頁分頁）**：改用更省記憶體的 `small` 或 `medium` 模型：

```powershell
python mp4_to_srt_intel_gpu.py "D:\Videos" --model small
```

> **Intel UHD Graphics 770 實務提醒**：
>
> * 執行時可開啟「工作管理員 > 效能 > GPU」，將其中一個圖表下拉切換為 **`Compute_0`** 或 **`3D`**，若曲線飆升即代表 Intel GPU 加速已成功生效。
> * 內顯使用的是**共用系統記憶體**，若你的電腦總記憶體為 16GB，執行轉錄前建議先關閉不必要的瀏覽器分頁，避免記憶體不足導致變慢或閃退。

### 4. 圖形介面（GUI）與 Windows 單一執行檔（`.exe`）

專案已延續 `mp4_to_srt_intel_gpu.py` 建立純視窗介面的 **`mp4_to_srt_intel_gpu_gui.py`**（核心邏輯抽離至 `whisper_intel_core.py`），支援多檔／資料夾批次轉錄、模型快取沿用、即時字幕顯示、自訂輸出資料夾與一鍵開啟資料夾。

* **直接以 Python 啟動 GUI**：

```powershell
pip install -r requirements-intel-gui.txt
python mp4_to_srt_intel_gpu_gui.py
```

* **在 Windows 本機一鍵打包成單一執行檔（`WhisperSRT-IntelGPU.exe`）**：

```powershell
.\build_exe.ps1
```

打包完成後會產出 **`dist\WhisperSRT-IntelGPU.exe`**，雙擊即可執行（不需安裝 Python，也不會跳出黑色命令提示字元視窗）。

* **透過 GitHub Actions 自動建置 Windows 單一執行檔**：
  * 本專案附帶 `.github/workflows/build-windows-exe.yml`，可在 GitHub 專案的 **Actions** 頁面手動觸發 **`Build Windows Single EXE (Intel GPU GUI)`**，或推送 `v*` 版本標籤，即可於 `windows-latest` 自動建置並下載 `WhisperSRT-IntelGPU.exe`。

---

## 步驟七（選用）：建立 `requirements.txt` 與 `.gitignore`（專案管理與換機還原用）

如果你想將專案資料夾內的腳本（`mp4_to_srt.py`、`mp4_to_srt_intel_gpu.py`、`setup_venv.ps1` 等）納入 Git 版控，或方便未來在另一台 Windows 電腦一鍵還原環境，建議在資料夾根目錄建立以下兩個檔案：

### 1. 建立 `requirements.txt`（一鍵還原環境用）

在根目錄新增 **`requirements.txt`**，依你的顯卡硬體決定是否取消最下方對應區塊的 `#` 註解：

```text
# === 核心必裝套件 ===
faster-whisper>=1.0.0
av<19
opencc-python-reimplemented

# === Intel GPU (內顯 / Arc) 加速用（若使用 mp4_to_srt_intel_gpu.py 請保留此行） ===
openvino-genai

# === NVIDIA 獨顯 (CUDA 12) 加速用（有 NVIDIA 顯卡時請取消以下兩行註解） ===
# nvidia-cublas-cu12
# nvidia-cudnn-cu12
```

日後換電腦或重新建立虛擬環境時，只要在啟用 `(venv)` 後執行這一行即可自動還原所有套件：

```powershell
pip install -r requirements.txt
```

### 2. 建立 `.gitignore`（Git 版本控制用）

在根目錄新增 **`.gitignore`**，避免將龐大的虛擬環境、OpenVINO 快取與影片／字幕檔誤傳上 Git：

```gitignore
# Python 虛擬環境
venv/
.venv/
env/

# Python 快取與暫存檔
__pycache__/
*.py[cod]
*$py.class
.pytest_cache/
*.egg-info/

# Intel OpenVINO GPU 編譯快取與本地模型權重
ov_cache/
models/
*.bin
*.pt
*.onnx
*.safetensors

# 測試用影片、音訊與產出的字幕檔
*.mp4
*.mkv
*.mov
*.avi
*.mp3
*.wav
*.m4a
*.srt
*.vtt

# VS Code 個人設定（由 setup_venv.ps1 自動產生，不需進版控）
.vscode/

# Windows / macOS 系統雜檔
Thumbs.db
Desktop.ini
.DS_Store
```

---

## 常見問題與排除（Troubleshooting）

1. **執行 `. .\setup_venv.ps1` 時出現中文亂碼、`UnexpectedToken` 或「字串遺漏結尾字元」錯誤**
   * **原因**：VS Code 預設以 **UTF-8（無 BOM）** 存檔，Windows PowerShell 5.1 讀取無 BOM 的 `.ps1` 檔時會誤判為 Big5 編碼，導致中文字串錯位並吃掉後方的 `"` 與 `}`。
   * **解決方法**：在 VS Code 開啟 `setup_venv.ps1` → 點擊右下角 `UTF-8` → **透過編碼儲存** → 選取 **含 BOM 的 UTF-8（UTF-8 with BOM）** 存檔；或直接執行以下指令轉檔後重跑：
     ```powershell
     $c = Get-Content -Path .\setup_venv.ps1 -Raw -Encoding UTF8; [System.IO.File]::WriteAllText("$PWD\setup_venv.ps1", $c, [System.Text.UTF8Encoding]::new($true))
     . .\setup_venv.ps1
     ```

2. **執行時出現 `TypeError: open() got an unexpected keyword argument 'metadata_errors'`**
   * 這是因為新版的 `av`（PyAV 19.x）移除了 `metadata_errors` 參數，但 `faster-whisper 1.2.1` 仍會傳入它。
   * **解決方法**：在 `(venv)` 虛擬環境中將 `av` 降級至 18.x 即可立刻修復：
     ```powershell
     pip install "av<19"
     ```

3. **安裝時出現 `ERROR: Failed to build 'av'`**
   * 代表虛擬環境不是用 Python 3.12 建立的（例如用到 3.15）。請回到 **步驟二**，執行 `. .\setup_venv.ps1 -Force` 重建虛擬環境，並確認 `python --version` 顯示 `3.12.x` 後再安裝。

4. **執行時出現 `cublas64_12.dll` 或 `cudnn_ops64_9.dll` 找不到**
   * 請確認已完成步驟三的 `pip install nvidia-cublas-cu12 nvidia-cudnn-cu12`。
   * 請確認 NVIDIA 顯卡驅動程式已更新至支援 CUDA 12 的版本。

5. **出現 `CUDA out of memory`（顯存不足）**
   * 請在指令加上 `--compute-type int8_float16`，或將模型改為 `--model medium`。

6. **使用 Intel GPU 執行 OpenVINO 時卡在載入畫面很久**
   * 這是正常現象。OpenVINO 第一次在 Intel GPU 上執行需要編譯計算圖（約 1～3 分鐘）。腳本已啟用 `ov_cache` 快取資料夾，第二次之後就會快速啟動。

7. **影片安靜片段出現重複鬼打牆字幕（幻覺現象）**
   * `mp4_to_srt.py` 已內建 `vad_filter=True` 過濾靜音。若仍有重複現象，可在 `model.transcribe(...)` 參數中額外加上 `condition_on_previous_text=False`。

8. **不想自動轉換用語（例如只想單純簡轉繁，不要把「視頻」轉成「影片」）**
   * 執行指令時加上 `--opencc s2tw` 或 `--opencc s2t` 即可。

---

## 番外篇：不想設定 Python？免安裝一鍵方案

如果你不想透過 Python 虛擬環境操作，也可以直接使用開源專案 [**Purfview/whisper-standalone-win**](https://github.com/Purfview/whisper-standalone-win/releases) 提供的 `Faster-Whisper-XXL` 免安裝版：

1. 至 GitHub Releases 下載 `Faster-Whisper-XXL` 壓縮檔並解壓縮。
2. 在解壓縮資料夾開啟 PowerShell，直接輸入以下指令即可產出繁體中文 SRT：

```powershell
.\faster-whisper-xxl.exe "D:\Videos\我的影片.mp4" --model large-v3-turbo --language zh --initial_prompt "以下是繁體中文的句子。" --output_format srt
```