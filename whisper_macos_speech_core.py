from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import wave
from pathlib import Path
from typing import Callable, Optional

from whisper_intel_core import (
    OPENCC_OPTIONS,
    PUNCTUATIONS,
    SUPPORTED_MEDIA_EXTENSIONS,
    collect_media_files,
    decode_audio_to_float32,
    format_timestamp,
    split_chunk_proportional,
    split_long_text,
)

# macOS 內建 Speech.framework 語系對應表
MACOS_LOCALE_OPTIONS = {
    "zh-TW": "繁體中文（台灣，zh-TW，預設）",
    "zh-CN": "簡體中文（zh-CN）",
    "en-US": "英文（美國，en-US）",
    "ja-JP": "日文（ja-JP）",
}

__all__ = [
    "MACOS_LOCALE_OPTIONS",
    "OPENCC_OPTIONS",
    "SUPPORTED_MEDIA_EXTENSIONS",
    "collect_media_files",
    "decode_audio_to_float32",
    "format_timestamp",
    "split_chunk_proportional",
    "split_long_text",
    "split_audio_by_silence",
    "parse_contextual_strings",
    "resolve_speech_helper_binary",
    "MacOSSpeechEngine",
]


def parse_contextual_strings(raw: Optional[str | list[str]]) -> list[str]:
    """將逗號／頓號／分號／換行分隔的自訂專有名詞文字整理為去重清單"""
    if not raw:
        return []
    pieces: list[str] = []
    if isinstance(raw, str):
        pieces = re.split(r"[,，、;；\r\n]+", raw)
    else:
        for item in raw:
            pieces.extend(re.split(r"[,，、;；\r\n]+", str(item)))

    seen: set[str] = set()
    terms: list[str] = []
    for p in pieces:
        cleaned = p.strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            terms.append(cleaned)
    return terms


def resolve_speech_helper_binary() -> Optional[Path]:
    """尋找已編譯的 macos_speech_helper 執行檔（支援 .app 內嵌與開發目錄）"""
    candidates: list[Path] = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "macos_speech_helper")
        exe_dir = Path(sys.executable).resolve().parent
        candidates.append(exe_dir / "macos_speech_helper")

    repo_dir = Path(__file__).resolve().parent
    candidates.append(repo_dir / "macos_speech_helper")
    candidates.append(repo_dir / "build" / "macos_speech_helper")

    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def ensure_speech_helper_binary(on_log: Optional[Callable[[str], None]] = None) -> Path:
    """確認 macos_speech_helper 存在；若尚未編譯且在 macOS 開發環境中則自動以 swiftc 編譯"""
    existing = resolve_speech_helper_binary()
    if existing is not None:
        return existing

    if sys.platform != "darwin":
        raise RuntimeError("macOS 內建語音辨識模型僅支援在 macOS 系統上執行。")

    swift_src = Path(__file__).resolve().parent / "macos_speech_helper.swift"
    if not swift_src.is_file():
        raise FileNotFoundError(f"找不到 Swift 語音辨識原始碼：{swift_src}")

    swiftc = shutil.which("swiftc")
    if not swiftc:
        raise RuntimeError(
            "找不到 swiftc 編譯器。請先在終端機執行 `xcode-select --install` 安裝 Xcode Command Line Tools。"
        )

    out_bin = Path(__file__).resolve().parent / "macos_speech_helper"
    if on_log:
        on_log("首次執行，正在編譯 macOS 內建語音辨識輔助程式 (macos_speech_helper)...")

    proc = subprocess.run(
        [swiftc, "-O", str(swift_src), "-o", str(out_bin)],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"編譯 macos_speech_helper 失敗：\n{proc.stderr.strip()}")
    return out_bin


def split_audio_by_silence(
    samples,
    sampling_rate: int = 16000,
    target_chunk_sec: float = 45.0,
    min_chunk_sec: float = 30.0,
    max_chunk_sec: float = 55.0,
) -> list[tuple[float, object]]:
    """將長音訊在接近 target_chunk_sec 的最安靜處切分為多段，避開 SFSpeechRecognizer 1 分鐘上限且不切斷字詞"""
    try:
        import numpy as np

        audio = np.asarray(samples, dtype=np.float32)
        has_np = True
    except ImportError:
        audio = list(samples)
        has_np = False

    total_samples = len(audio)
    if total_samples == 0:
        return []

    max_len = int(max_chunk_sec * sampling_rate)
    if total_samples <= max_len:
        return [(0.0, audio)]

    min_len = int(min_chunk_sec * sampling_rate)
    target_len = int(target_chunk_sec * sampling_rate)
    win_len = max(1, int(0.1 * sampling_rate))  # 100ms RMS 能量視窗

    chunks: list[tuple[float, object]] = []
    pos = 0
    while pos < total_samples:
        remaining = total_samples - pos
        if remaining <= max_len:
            chunks.append((pos / sampling_rate, audio[pos:]))
            break

        search_start = pos + min_len
        search_end = min(total_samples - win_len, pos + max_len)
        if search_end <= search_start:
            cut = min(total_samples, pos + target_len)
        else:
            segment = audio[search_start:search_end]
            num_windows = len(segment) // win_len
            if num_windows > 0:
                if has_np:
                    framed = segment[: num_windows * win_len].reshape(num_windows, win_len)
                    energies = np.mean(framed * framed, axis=1)
                    best_idx = int(np.argmin(energies))
                else:
                    best_idx = 0
                    best_energy = float("inf")
                    for w_idx in range(num_windows):
                        w_start = w_idx * win_len
                        window = segment[w_start : w_start + win_len]
                        energy = sum(x * x for x in window) / win_len
                        if energy < best_energy:
                            best_energy = energy
                            best_idx = w_idx
                cut = search_start + best_idx * win_len + win_len // 2
            else:
                cut = min(total_samples, pos + target_len)

        chunks.append((pos / sampling_rate, audio[pos:cut]))
        pos = cut

    return chunks


def _write_wav_pcm16(wav_path: Path, samples, sampling_rate: int = 16000) -> None:
    try:
        import numpy as np

        clipped = np.clip(np.asarray(samples, dtype=np.float32), -1.0, 1.0)
        raw_bytes = (clipped * 32767.0).astype(np.int16).tobytes()
    except ImportError:
        import array

        pcm = array.array(
            "h",
            (int(max(-1.0, min(1.0, float(x))) * 32767.0) for x in samples),
        )
        raw_bytes = pcm.tobytes()

    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sampling_rate)
        wf.writeframes(raw_bytes)


def group_speech_segments(
    full_text: str,
    segments: list[dict],
    chunk_offset: float,
    chunk_duration: float,
    max_chars: int,
) -> list[tuple[float, float, str]]:
    """將 Apple Speech 回傳的詞級 segments 與帶標點文字整理為符合 max_chars 的字幕時間軸"""
    full_text = full_text.strip()
    if not full_text:
        return []

    # 若有詞級時間軸，取得實際起訖時間，搭配帶標點的 full_text 按比例精準切句
    valid_starts = [float(s["start"]) for s in segments if "start" in s]
    valid_ends = [float(s["end"]) for s in segments if "end" in s and float(s["end"]) > 0]

    if valid_starts and valid_ends:
        seg_start = chunk_offset + max(0.0, min(valid_starts))
        seg_end = chunk_offset + min(chunk_duration, max(valid_ends))
        if seg_end <= seg_start:
            seg_end = chunk_offset + chunk_duration
    else:
        seg_start = chunk_offset
        seg_end = chunk_offset + chunk_duration

    # 若單段時間很長且詞級時間軸充足，先依停頓 (> 0.6s) 分大段再切細句，時間軸更貼合口語停頓
    if len(segments) >= 2:
        has_punct = any(ch in PUNCTUATIONS for ch in full_text)
        if not has_punct:
            grouped: list[tuple[float, float, str]] = []
            buf_text = ""
            buf_start: Optional[float] = None
            buf_end = 0.0
            for s in segments:
                st = chunk_offset + max(0.0, float(s.get("start", 0.0)))
                ed = chunk_offset + max(float(s.get("start", 0.0)), float(s.get("end", 0.0)))
                txt = str(s.get("text", "")).strip()
                if not txt:
                    continue
                if buf_start is not None and (st - buf_end > 0.6 or (max_chars > 0 and len(buf_text) + len(txt) > max_chars)):
                    grouped.extend(split_chunk_proportional(buf_text, buf_start, buf_end, max_chars))
                    buf_text = ""
                    buf_start = None
                if buf_start is None:
                    buf_start = st
                # 英文單字之間補空白
                if buf_text and buf_text[-1].isascii() and txt[0].isascii():
                    buf_text += " " + txt
                else:
                    buf_text += txt
                buf_end = max(buf_end, ed)
            if buf_text and buf_start is not None:
                grouped.extend(split_chunk_proportional(buf_text, buf_start, buf_end, max_chars))
            if grouped:
                return grouped

    return split_chunk_proportional(full_text, seg_start, seg_end, max_chars)


class MacOSSpeechEngine:
    """使用 macOS 作業系統內建 Speech.framework 離線模型進行轉錄（免下載 Whisper 權重）"""

    def transcribe_files(
        self,
        video_files: list[Path],
        locale: str = "zh-TW",
        on_device_only: bool = True,
        opencc_mode: str = "none",
        max_chars: int = 20,
        contextual_strings: Optional[str | list[str]] = None,
        output_dir: Optional[Path] = None,
        stop_event: Optional[threading.Event] = None,
        on_log: Optional[Callable[[str], None]] = None,
        on_status: Optional[Callable[[str], None]] = None,
        on_progress: Optional[Callable[[int, int], None]] = None,
        on_subtitle: Optional[Callable[[str], None]] = None,
    ) -> list[Path]:
        if not video_files:
            raise ValueError("沒有可轉換的影音檔案。")

        helper_bin = ensure_speech_helper_binary(on_log=on_log)
        context_terms = parse_contextual_strings(contextual_strings)

        cc = None
        if opencc_mode != "none":
            from opencc import OpenCC

            cc = OpenCC(opencc_mode)

        if output_dir is not None:
            output_dir.mkdir(parents=True, exist_ok=True)

        mode_label = "本機離線模型 (On-Device)" if on_device_only else "本機優先（必要時雲端輔助）"
        if on_log:
            on_log(f"使用 macOS 系統內建語音模型 | 語系={locale} | 模式={mode_label}")
            if context_terms:
                preview = ", ".join(context_terms[:10])
                suffix = f" ...等共 {len(context_terms)} 個詞彙" if len(context_terms) > 10 else ""
                on_log(f"已套用自訂專有名詞提示（{len(context_terms)} 個）：{preview}{suffix}")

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
            audio_chunks = split_audio_by_silence(raw_speech, sampling_rate=16000)

            srt_path = (
                output_dir / f"{video_path.stem}.srt"
                if output_dir is not None
                else video_path.with_suffix(".srt")
            )

            srt_idx = 1
            with tempfile.TemporaryDirectory(prefix="macos_speech_") as tmp_dir, open(
                srt_path, "w", encoding="utf-8"
            ) as f:
                tmp_root = Path(tmp_dir)
                context_file: Optional[Path] = None
                if context_terms:
                    context_file = tmp_root / "context_terms.txt"
                    context_file.write_text("\n".join(context_terms), encoding="utf-8")

                for chunk_i, (offset_sec, chunk_samples) in enumerate(audio_chunks, start=1):
                    if stop_event and stop_event.is_set():
                        if on_log:
                            on_log("已收到停止指令，中止目前檔案剩餘片段。")
                        break

                    if on_status and len(audio_chunks) > 1:
                        on_status(
                            f"[{file_idx}/{total}] {video_path.name} — 正在辨識片段 {chunk_i}/{len(audio_chunks)}..."
                        )

                    wav_path = tmp_root / f"chunk_{chunk_i:04d}.wav"
                    _write_wav_pcm16(wav_path, chunk_samples, sampling_rate=16000)
                    chunk_duration = len(chunk_samples) / 16000.0

                    cmd = [str(helper_bin), str(wav_path), locale]
                    if not on_device_only:
                        cmd.append("--allow-cloud")
                    if context_file is not None:
                        cmd.extend(["--context-file", str(context_file)])

                    proc = subprocess.run(cmd, capture_output=True, text=True)
                    if proc.returncode != 0:
                        err_msg = proc.stderr.strip() or f"macos_speech_helper 執行失敗（exit {proc.returncode}）"
                        raise RuntimeError(err_msg)

                    payload = json.loads(proc.stdout.strip() or "{}")
                    full_text = str(payload.get("text", "")).strip()
                    segments = payload.get("segments") or []

                    if cc and full_text:
                        full_text = cc.convert(full_text)
                        for seg in segments:
                            if "text" in seg:
                                seg["text"] = cc.convert(str(seg["text"]))

                    sub_chunks = group_speech_segments(
                        full_text=full_text,
                        segments=segments,
                        chunk_offset=offset_sec,
                        chunk_duration=chunk_duration,
                        max_chars=max_chars,
                    )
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
