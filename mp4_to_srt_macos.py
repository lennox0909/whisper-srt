import argparse
import sys
from pathlib import Path

from whisper_macos_speech_core import (
    MACOS_LOCALE_OPTIONS,
    SUPPORTED_MEDIA_EXTENSIONS,
    MacOSSpeechEngine,
    collect_media_files,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="使用 macOS 系統內建語音模型 (Apple Speech) 將 MP4 / 影音檔轉為繁體中文 SRT 字幕（免下載模型）"
    )
    parser.add_argument("input", help="輸入的影音檔案路徑，或包含多個影音檔的資料夾路徑")
    parser.add_argument(
        "--locale",
        default="zh-TW",
        choices=list(MACOS_LOCALE_OPTIONS.keys()),
        help="辨識語系：預設 zh-TW（繁體中文台灣），另有 zh-CN / en-US / ja-JP",
    )
    parser.add_argument(
        "--allow-cloud",
        action="store_true",
        help="允許在未下載離線語系套件時改由 Apple 雲端語音辨識（預設強制本機離線辨識）",
    )
    parser.add_argument(
        "--opencc",
        default="none",
        choices=["none", "s2twp", "s2tw", "s2t"],
        help="繁簡轉換模式：zh-TW 原生已是繁體故預設 none；若辨識 zh-CN 可設為 s2twp",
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
    parser.add_argument(
        "--context",
        default=None,
        help="自訂專有名詞提示（以逗號分隔，例如：\"Whisper,OpenVINO,Apple Silicon\"）",
    )
    parser.add_argument(
        "--context-file",
        default=None,
        help="從文字檔讀取自訂專有名詞提示（每行一個詞彙或以逗號分隔）",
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

    context_sources: list[str] = []
    if args.context:
        context_sources.append(args.context)
    if args.context_file:
        ctx_path = Path(args.context_file).expanduser()
        if not ctx_path.is_file():
            print(f"錯誤：找不到詞庫檔案 -> {ctx_path}")
            sys.exit(1)
        context_sources.append(ctx_path.read_text(encoding="utf-8"))

    engine = MacOSSpeechEngine()
    engine.transcribe_files(
        video_files=video_files,
        locale=args.locale,
        on_device_only=(not args.allow_cloud),
        opencc_mode=args.opencc,
        max_chars=args.max_chars,
        contextual_strings=context_sources or None,
        output_dir=output_dir,
        on_log=print,
        on_subtitle=print,
    )


if __name__ == "__main__":
    main()
