import argparse
import sys
from pathlib import Path

from whisper_intel_core import (
    MODEL_MAP,
    PUNCTUATIONS,
    IntelWhisperEngine,
    collect_media_files,
    format_timestamp,
    get_default_cache_dir,
    split_chunk_proportional,
    split_long_text,
)

__all__ = [
    "MODEL_MAP",
    "PUNCTUATIONS",
    "format_timestamp",
    "split_long_text",
    "split_chunk_proportional",
    "main",
]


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

    video_files = collect_media_files(target, recursive=False, extensions=(".mp4",))
    if not video_files:
        print(f"在資料夾中找不到任何 .mp4 檔案 -> {target}")
        sys.exit(1)

    engine = IntelWhisperEngine()
    engine.transcribe_files(
        video_files=video_files,
        model_key=args.model,
        device=args.device,
        opencc_mode=args.opencc,
        max_chars=args.max_chars,
        language_key="zh",
        cache_dir=get_default_cache_dir(prefer_local=True),
        on_log=print,
        on_subtitle=print,
    )


if __name__ == "__main__":
    main()

