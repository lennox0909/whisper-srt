import argparse
import sys
from pathlib import Path

from whisper_mlx_core import (
    MLX_LANGUAGE_CODES,
    MLX_MODEL_MAP,
    SUPPORTED_MEDIA_EXTENSIONS,
    MLXWhisperEngine,
    collect_media_files,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="使用 macOS Apple Silicon (MLX GPU) 將 MP4 / 影音檔轉為繁體中文 SRT 字幕"
    )
    parser.add_argument("input", help="輸入的影音檔案路徑，或包含多個影音檔的資料夾路徑")
    parser.add_argument(
        "--model",
        default="large-v3-turbo",
        choices=list(MLX_MODEL_MAP.keys()),
        help="模型選擇：large-v3-turbo (推薦，快又準)、large-v3、medium、small",
    )
    parser.add_argument(
        "--language",
        default="zh",
        choices=list(MLX_LANGUAGE_CODES.keys()),
        help="來源語言：zh (預設中文)、en、ja、auto (自動偵測)",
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
    parser.add_argument(
        "--recursive",
        action="store_true",
        help="當輸入為資料夾時，一併遞迴掃描子資料夾",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="自訂 SRT 輸出資料夾（省略則輸出於原影片同資料夾）",
    )
    args = parser.parse_args()

    target = Path(args.input).expanduser()
    if not target.exists():
        print(f"錯誤：找不到路徑 -> {target}")
        sys.exit(1)

    video_files = collect_media_files(
        target,
        recursive=args.recursive,
        extensions=SUPPORTED_MEDIA_EXTENSIONS,
    )
    if not video_files:
        print(f"在資料夾中找不到任何支援的影音檔 -> {target}")
        sys.exit(1)

    output_dir = Path(args.output_dir).expanduser() if args.output_dir else None

    engine = MLXWhisperEngine()
    engine.transcribe_files(
        video_files=video_files,
        model_key=args.model,
        opencc_mode=args.opencc,
        max_chars=args.max_chars,
        language_key=args.language,
        output_dir=output_dir,
        on_log=print,
        on_subtitle=print,
    )


if __name__ == "__main__":
    main()
