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
