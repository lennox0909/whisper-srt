import tempfile
import unittest
from pathlib import Path

from whisper_intel_core import (
    MODEL_MAP,
    collect_media_files,
    format_timestamp,
    get_default_cache_dir,
    split_chunk_proportional,
    split_long_text,
)


class TestWhisperIntelCore(unittest.TestCase):
    def test_format_timestamp(self) -> None:
        self.assertEqual(format_timestamp(0.0), "00:00:00,000")
        self.assertEqual(format_timestamp(-5.0), "00:00:00,000")
        self.assertEqual(format_timestamp(65.432), "00:01:05,432")
        self.assertEqual(format_timestamp(3661.9994), "01:01:01,999")

    def test_split_long_text_keeps_english_words(self) -> None:
        text = "這是一段包含OpenVINO與Whisper模型的長句子測試"
        parts = split_long_text(text, max_chars=12)
        self.assertGreater(len(parts), 1)
        self.assertEqual("".join(parts), text)
        self.assertTrue(any("OpenVINO" in p for p in parts))
        self.assertTrue(any("Whisper" in p for p in parts))

    def test_split_chunk_proportional_preserves_bounds(self) -> None:
        text = "大家好，今天要介紹如何使用Intel GPU加速轉錄字幕，速度非常快！"
        chunks = split_chunk_proportional(text, 10.0, 20.0, max_chars=15)
        self.assertGreater(len(chunks), 1)
        self.assertAlmostEqual(chunks[0][0], 10.0)
        self.assertAlmostEqual(chunks[-1][1], 20.0)
        for st, ed, sub_text in chunks:
            self.assertLessEqual(st, ed)
            self.assertTrue(sub_text)

    def test_split_chunk_proportional_disabled_when_zero(self) -> None:
        text = "這是一段不會被切分的文字，即使很長也保持完整。"
        chunks = split_chunk_proportional(text, 1.0, 5.0, max_chars=0)
        self.assertEqual(chunks, [(1.0, 5.0, text)])

    def test_collect_media_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "b.mp4").write_bytes(b"")
            (root / "a.MP4").write_bytes(b"")
            (root / "ignore.txt").write_text("hi", encoding="utf-8")
            sub = root / "sub"
            sub.mkdir()
            (sub / "c.mp4").write_bytes(b"")

            non_recursive = collect_media_files(root, recursive=False, extensions=(".mp4",))
            self.assertEqual([p.name for p in non_recursive], ["a.MP4", "b.mp4"])

            recursive = collect_media_files(root, recursive=True, extensions=(".mp4",))
            self.assertEqual([p.name for p in recursive], ["a.MP4", "b.mp4", "c.mp4"])

    def test_model_map_and_cache_dir(self) -> None:
        self.assertIn("large-v3-turbo", MODEL_MAP)
        self.assertIn("medium", MODEL_MAP)
        self.assertIn("small", MODEL_MAP)
        self.assertEqual(get_default_cache_dir(prefer_local=True), Path("ov_cache"))


if __name__ == "__main__":
    unittest.main()
