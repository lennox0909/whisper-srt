from __future__ import annotations

import math
import os
import re
import sys
import threading
from pathlib import Path
from typing import Callable, Optional

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

PUNCTUATIONS = set("，。！？；：、,!?;:")

# Intel 官方預先轉換好的 OpenVINO INT8 模型（節省共用 GPU 記憶體，適合 UHD 770 等內顯）
MODEL_MAP = {
    "large-v3-turbo": "OpenVINO/whisper-large-v3-turbo-int8-ov",
    "medium": "OpenVINO/whisper-medium-int8-ov",
    "small": "OpenVINO/whisper-small-int8-ov",
}

MODEL_DESCRIPTIONS = {
    "large-v3-turbo": "large-v3-turbo（推薦，快又準）",
    "medium": "medium（平衡，省記憶體）",
    "small": "small（最快，最省記憶體）",
}

DEVICE_OPTIONS = ["GPU", "CPU", "AUTO"]

OPENCC_OPTIONS = {
    "s2twp": "s2twp（台灣繁體 + 慣用詞）",
    "s2tw": "s2tw（台灣繁體）",
    "s2t": "s2t（標準繁體）",
    "none": "none（不轉換）",
}

LANGUAGE_OPTIONS = {
    "zh": ("中文（預設）", "<|zh|>"),
    "en": ("英文", "<|en|>"),
    "ja": ("日文", "<|ja|>"),
    "auto": ("自動偵測", None),
}

SUPPORTED_MEDIA_EXTENSIONS = (
    ".mp4",
    ".mkv",
    ".mov",
    ".avi",
    ".webm",
    ".mp3",
    ".wav",
    ".m4a",
)


def setup_frozen_dll_paths() -> None:
    """在 Windows PyInstaller 單一執行檔環境中，主動註冊 OpenVINO 與 PyAV 的 DLL 目錄"""
    if sys.platform != "win32":
        return

    base_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    candidate_dirs = [
        base_dir,
        base_dir / "openvino" / "libs",
        base_dir / "openvino_genai",
        base_dir / "openvino_tokenizers" / "lib",
        base_dir / "av.libs",
    ]

    current_path = os.environ.get("PATH", "")
    added: list[str] = []
    for d in candidate_dirs:
        if d.is_dir():
            d_str = str(d)
            try:
                os.add_dll_directory(d_str)
            except (AttributeError, OSError):
                pass
            if d_str not in current_path:
                added.append(d_str)

    if added:
        os.environ["PATH"] = os.pathsep.join(added) + os.pathsep + current_path


def get_default_cache_dir(prefer_local: bool = False) -> Path:
    """取得 OpenVINO 模型編譯快取目錄"""
    if prefer_local and not getattr(sys, "frozen", False):
        return Path("ov_cache")

    if sys.platform == "win32":
        local_appdata = os.environ.get("LOCALAPPDATA")
        if local_appdata:
            return Path(local_appdata) / "WhisperSRT_IntelGPU" / "ov_cache"
    return Path.home() / ".cache" / "whisper-srt-intel-gpu" / "ov_cache"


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


def split_chunk_proportional(
    text: str,
    start: float,
    end: float,
    max_chars: int,
) -> list[tuple[float, float, str]]:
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


def decode_audio_to_float32(input_file: str | Path, sampling_rate: int = 16000):
    """使用 PyAV 直接將影片／音訊解碼為單聲道 16kHz float32 陣列（不需外掛 FFmpeg，也不需 ctranslate2）"""
    import av
    import numpy as np

    resampler = av.audio.resampler.AudioResampler(
        format="s16",
        layout="mono",
        rate=sampling_rate,
    )

    chunks = []
    with av.open(str(input_file), mode="r") as container:
        audio_streams = [s for s in container.streams if s.type == "audio"]
        if not audio_streams:
            raise ValueError(f"檔案中找不到音訊軌：{input_file}")

        stream = audio_streams[0]
        for frame in container.decode(stream):
            frame.pts = None
            for resampled in resampler.resample(frame):
                chunks.append(resampled.to_ndarray().reshape(-1))

        # 沖出重取樣器緩衝區剩餘資料
        for resampled in resampler.resample(None):
            chunks.append(resampled.to_ndarray().reshape(-1))

    if not chunks:
        return np.zeros(0, dtype=np.float32)

    audio_i16 = np.concatenate(chunks)
    return audio_i16.astype(np.float32) / 32768.0


def collect_media_files(
    target: Path,
    recursive: bool = False,
    extensions: tuple[str, ...] = (".mp4",),
) -> list[Path]:
    """收集單一檔案或資料夾內符合副檔名的影音檔"""
    if target.is_file():
        return [target]
    if not target.is_dir():
        return []

    ext_set = {e.lower() for e in extensions}
    iterator = target.rglob("*") if recursive else target.iterdir()
    files = [p for p in iterator if p.is_file() and p.suffix.lower() in ext_set]
    return sorted(files, key=lambda p: str(p).lower())


class IntelWhisperEngine:
    """封裝 OpenVINO GenAI WhisperPipeline，支援快取已載入模型與回呼回報"""

    def __init__(self) -> None:
        self._pipe = None
        self._pipe_key: Optional[tuple[str, str, str]] = None

    def clear_cache(self) -> None:
        self._pipe = None
        self._pipe_key = None

    def ensure_pipeline(
        self,
        model_key: str,
        device: str = "GPU",
        cache_dir: Optional[Path] = None,
        on_log: Optional[Callable[[str], None]] = None,
        on_status: Optional[Callable[[str], None]] = None,
    ):
        setup_frozen_dll_paths()

        if model_key not in MODEL_MAP:
            raise ValueError(f"不支援的模型名稱：{model_key}")

        resolved_cache = (cache_dir or get_default_cache_dir()).resolve()
        resolved_cache.mkdir(parents=True, exist_ok=True)
        key = (model_key, device, str(resolved_cache))

        if self._pipe is not None and self._pipe_key == key:
            if on_log:
                on_log(f"沿用已載入的模型：{model_key} ({device})")
            return self._pipe

        # 釋放舊模型以節省記憶體
        self._pipe = None
        self._pipe_key = None

        import openvino_genai as ov_genai
        from huggingface_hub import snapshot_download

        repo_id = MODEL_MAP[model_key]
        if on_status:
            on_status(f"正在下載／確認模型：{model_key}...")
        if on_log:
            on_log(f"正在準備 OpenVINO 模型：{repo_id}（首次執行會自動下載）...")

        model_dir = snapshot_download(repo_id=repo_id)

        if on_status:
            on_status(f"正在載入並編譯模型至 Intel {device}（首次約需 1～3 分鐘）...")
        if on_log:
            on_log(f"正在載入模型至 Intel {device}...")
            on_log(f"（首次在 Intel GPU 編譯模型約需 1～3 分鐘，之後會讀取快取秒速啟動：{resolved_cache}）")

        self._pipe = ov_genai.WhisperPipeline(
            model_dir,
            device=device,
            CACHE_DIR=str(resolved_cache),
        )
        self._pipe_key = key
        return self._pipe

    def transcribe_files(
        self,
        video_files: list[Path],
        model_key: str = "large-v3-turbo",
        device: str = "GPU",
        opencc_mode: str = "s2twp",
        max_chars: int = 20,
        language_key: str = "zh",
        output_dir: Optional[Path] = None,
        cache_dir: Optional[Path] = None,
        stop_event: Optional[threading.Event] = None,
        on_log: Optional[Callable[[str], None]] = None,
        on_status: Optional[Callable[[str], None]] = None,
        on_progress: Optional[Callable[[int, int], None]] = None,
        on_subtitle: Optional[Callable[[str], None]] = None,
    ) -> list[Path]:
        if not video_files:
            raise ValueError("沒有可轉換的影音檔案。")

        pipe = self.ensure_pipeline(
            model_key=model_key,
            device=device,
            cache_dir=cache_dir,
            on_log=on_log,
            on_status=on_status,
        )

        if stop_event and stop_event.is_set():
            return []

        from opencc import OpenCC

        cc = OpenCC(opencc_mode) if opencc_mode != "none" else None
        lang_token = LANGUAGE_OPTIONS.get(language_key, ("中文（預設）", "<|zh|>"))[1]

        if output_dir is not None:
            output_dir.mkdir(parents=True, exist_ok=True)

        generated_srts: list[Path] = []
        total = len(video_files)

        for file_idx, video_path in enumerate(video_files, start=1):
            if stop_event and stop_event.is_set():
                if on_log:
                    on_log("已收到停止指令，中止後續檔案轉換。")
                break

            if on_progress:
                on_progress(file_idx - 1, total)
            if on_status:
                on_status(f"[{file_idx}/{total}] 正在解碼並轉錄：{video_path.name}")
            if on_log:
                on_log(f"\n[{file_idx}/{total}] 開始解碼並轉錄：{video_path.name}")

            raw_speech = decode_audio_to_float32(video_path, sampling_rate=16000)
            duration = len(raw_speech) / 16000.0

            gen_kwargs: dict = {
                "task": "transcribe",
                "return_timestamps": True,
            }
            if lang_token:
                gen_kwargs["language"] = lang_token

            result = pipe.generate(raw_speech.tolist(), **gen_kwargs)

            srt_path = (
                output_dir / f"{video_path.stem}.srt"
                if output_dir is not None
                else video_path.with_suffix(".srt")
            )
            chunks = result.chunks or []

            srt_idx = 1
            with open(srt_path, "w", encoding="utf-8") as f:
                for chunk in chunks:
                    start_ts = chunk.start_ts
                    end_ts = duration if chunk.end_ts < 0 else chunk.end_ts
                    text = chunk.text.strip()

                    if cc:
                        text = cc.convert(text)

                    sub_chunks = split_chunk_proportional(text, start_ts, end_ts, max_chars)
                    for st, ed, sub_text in sub_chunks:
                        start_str = format_timestamp(st)
                        end_str = format_timestamp(ed)
                        f.write(f"{srt_idx}\n{start_str} --> {end_str}\n{sub_text}\n\n")
                        line = f"[{start_str} --> {end_str}] {sub_text}"
                        if on_subtitle:
                            on_subtitle(line)
                        elif on_log:
                            on_log(line)
                        srt_idx += 1

            generated_srts.append(srt_path)
            if on_log:
                on_log(f"完成！已儲存至：{srt_path}")
            if on_progress:
                on_progress(file_idx, total)

        return generated_srts
