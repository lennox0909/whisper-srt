from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Callable, Optional

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

from whisper_intel_core import (
    LANGUAGE_OPTIONS,
    OPENCC_OPTIONS,
    SUPPORTED_MEDIA_EXTENSIONS,
    collect_media_files,
    decode_audio_to_float32,
    format_timestamp,
    split_chunk_proportional,
    split_long_text,
)

# Hugging Face MLX Community 預先轉換好的 Apple Silicon 原生模型
MLX_MODEL_MAP = {
    "large-v3-turbo": "mlx-community/whisper-large-v3-turbo",
    "large-v3": "mlx-community/whisper-large-v3-mlx",
    "medium": "mlx-community/whisper-medium-mlx",
    "small": "mlx-community/whisper-small-mlx",
}

MLX_MODEL_DESCRIPTIONS = {
    "large-v3-turbo": "large-v3-turbo（推薦，快又準）",
    "large-v3": "large-v3（最高準確度，建議 16GB+ RAM）",
    "medium": "medium（平衡，省記憶體）",
    "small": "small（最快，8GB RAM 友善）",
}

MLX_LANGUAGE_CODES = {
    "zh": "zh",
    "en": "en",
    "ja": "ja",
    "auto": None,
}

__all__ = [
    "MLX_MODEL_MAP",
    "MLX_MODEL_DESCRIPTIONS",
    "MLX_LANGUAGE_CODES",
    "LANGUAGE_OPTIONS",
    "OPENCC_OPTIONS",
    "SUPPORTED_MEDIA_EXTENSIONS",
    "collect_media_files",
    "decode_audio_to_float32",
    "format_timestamp",
    "split_chunk_proportional",
    "split_long_text",
    "MLXWhisperEngine",
]


class MLXWhisperEngine:
    """封裝 Apple Silicon 原生 MLX Whisper 推論流程（利用 Metal GPU 與統一記憶體加速）"""

    def transcribe_files(
        self,
        video_files: list[Path],
        model_key: str = "large-v3-turbo",
        opencc_mode: str = "s2twp",
        max_chars: int = 20,
        language_key: str = "zh",
        output_dir: Optional[Path] = None,
        stop_event: Optional[threading.Event] = None,
        on_log: Optional[Callable[[str], None]] = None,
        on_status: Optional[Callable[[str], None]] = None,
        on_progress: Optional[Callable[[int, int], None]] = None,
        on_subtitle: Optional[Callable[[str], None]] = None,
    ) -> list[Path]:
        if not video_files:
            raise ValueError("沒有可轉換的影音檔案。")
        if model_key not in MLX_MODEL_MAP:
            raise ValueError(f"不支援的模型名稱：{model_key}")

        import mlx_whisper
        from opencc import OpenCC

        repo_id = MLX_MODEL_MAP[model_key]
        cc = OpenCC(opencc_mode) if opencc_mode != "none" else None
        lang_code = MLX_LANGUAGE_CODES.get(language_key, "zh")

        if output_dir is not None:
            output_dir.mkdir(parents=True, exist_ok=True)

        if on_status:
            on_status(f"正在準備 Apple Silicon MLX 模型：{model_key}...")
        if on_log:
            on_log(f"使用 Apple Silicon MLX 模型：{repo_id}（首次執行會自動從 Hugging Face 下載）")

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

            # 使用 PyAV 直接解碼為 16kHz float32 numpy 陣列，免額外安裝 ffmpeg
            raw_speech = decode_audio_to_float32(video_path, sampling_rate=16000)

            transcribe_kwargs: dict = {
                "path_or_hf_repo": repo_id,
                "condition_on_previous_text": False,
                "verbose": False,
            }
            if lang_code:
                transcribe_kwargs["language"] = lang_code
                if lang_code == "zh":
                    transcribe_kwargs["initial_prompt"] = "以下是繁體中文與英文混合的演講內容。"

            result = mlx_whisper.transcribe(raw_speech, **transcribe_kwargs)
            segments = result.get("segments", []) if isinstance(result, dict) else []

            srt_path = (
                output_dir / f"{video_path.stem}.srt"
                if output_dir is not None
                else video_path.with_suffix(".srt")
            )

            srt_idx = 1
            with open(srt_path, "w", encoding="utf-8") as f:
                for seg in segments:
                    start_ts = float(seg.get("start", 0.0))
                    end_ts = float(seg.get("end", start_ts))
                    text = str(seg.get("text", "")).strip()
                    if not text:
                        continue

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
