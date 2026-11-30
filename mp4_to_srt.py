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
