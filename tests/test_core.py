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


class TestAppConfig(unittest.TestCase):
    def test_load_project_app_config(self) -> None:
        from app_config import format_window_title, load_app_config

        cfg = load_app_config()
        self.assertTrue(cfg["build"]["exe_name"].strip())
        self.assertTrue(cfg["app"]["title"].strip())
        self.assertTrue(cfg["app"]["version"].strip())
        self.assertTrue(format_window_title(cfg).strip())
        self.assertTrue(cfg["macos"]["app_name"].strip())
        self.assertTrue(cfg["macos"]["title"].strip())
        self.assertTrue(format_window_title(cfg, section="macos").strip())

    def test_load_custom_yaml_and_fallback_parser(self) -> None:
        from app_config import _parse_simple_yaml, format_window_title, load_app_config

        custom_yaml = (
            'app:\n'
            '  window_title: "{title} ({version})"\n'
            '  title: "我的字幕工具"\n'
            '  subtitle: "自訂副標題"\n'
            '  version: "2.1.0"\n'
            'build:\n'
            '  exe_name: "MyWhisperTool"\n'
        )
        parsed = _parse_simple_yaml(custom_yaml)
        self.assertEqual(parsed["build"]["exe_name"], "MyWhisperTool")
        self.assertEqual(parsed["app"]["title"], "我的字幕工具")

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "app_config.yml"
            p.write_text(custom_yaml, encoding="utf-8")
            cfg = load_app_config(p)
            self.assertEqual(cfg["build"]["exe_name"], "MyWhisperTool")
            self.assertEqual(cfg["app"]["subtitle"], "自訂副標題")
            self.assertEqual(format_window_title(cfg), "我的字幕工具 (2.1.0)")


class TestMLXCore(unittest.TestCase):
    def test_mlx_model_map(self) -> None:
        from whisper_mlx_core import MLX_MODEL_MAP

        self.assertIn("large-v3-turbo", MLX_MODEL_MAP)
        self.assertIn("large-v3", MLX_MODEL_MAP)
        self.assertIn("medium", MLX_MODEL_MAP)
        self.assertIn("small", MLX_MODEL_MAP)

    def test_mlx_engine_transcribe_with_mocks(self) -> None:
        import sys
        from types import SimpleNamespace
        from unittest.mock import patch

        import whisper_mlx_core as mlx_core

        fake_mlx = SimpleNamespace(
            transcribe=lambda audio, **kwargs: {
                "segments": [
                    {"start": 0.0, "end": 4.0, "text": "大家好，歡迎使用Apple Silicon進行快速語音轉錄！"}
                ]
            }
        )
        fake_opencc = SimpleNamespace(OpenCC=lambda mode: SimpleNamespace(convert=lambda s: s))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "sample.mp4"
            video.write_bytes(b"")

            with (
                patch.dict(sys.modules, {"mlx_whisper": fake_mlx, "opencc": fake_opencc}),
                patch.object(mlx_core, "decode_audio_to_float32", return_value=[0.0] * 16000),
            ):
                engine = mlx_core.MLXWhisperEngine()
                srts = engine.transcribe_files(
                    video_files=[video],
                    model_key="large-v3-turbo",
                    opencc_mode="s2twp",
                    max_chars=15,
                    language_key="zh",
                )
                self.assertEqual(len(srts), 1)
                content = srts[0].read_text(encoding="utf-8")
                self.assertIn("00:00:00,000 -->", content)
                self.assertIn("00:00:04,000", content)
                self.assertIn("Apple", content)
                self.assertIn("Silicon", content)


class TestMacOSSpeechCore(unittest.TestCase):
    def test_split_audio_by_silence_finds_quiet_cut(self) -> None:
        from whisper_macos_speech_core import split_audio_by_silence

        sr = 100  # 低取樣率即可快速驗證靜音切點演算法
        # 70 秒音訊，在第 42 秒處插入 1 秒完全靜音
        audio = [0.2] * (70 * sr)
        for i in range(42 * sr, 43 * sr):
            audio[i] = 0.0

        chunks = split_audio_by_silence(audio, sampling_rate=sr)
        self.assertEqual(len(chunks), 2)
        self.assertAlmostEqual(chunks[0][0], 0.0)
        # 第二段起始點應落在 42~43 秒的靜音區間內
        self.assertGreaterEqual(chunks[1][0], 41.9)
        self.assertLessEqual(chunks[1][0], 43.1)

    def test_macos_speech_engine_transcribe_with_mocks(self) -> None:
        import json
        from types import SimpleNamespace
        from unittest.mock import patch

        import whisper_macos_speech_core as speech_core

        fake_stdout = json.dumps(
            {
                "text": "大家好，這是使用macOS系統內建語音模型產生的字幕！",
                "segments": [
                    {"start": 0.2, "end": 1.0, "text": "大家好"},
                    {"start": 1.1, "end": 3.8, "text": "這是使用macOS系統內建語音模型產生的字幕"},
                ],
            },
            ensure_ascii=False,
        )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "demo.mp4"
            video.write_bytes(b"")
            fake_helper = root / "macos_speech_helper"
            fake_helper.write_bytes(b"")

            with (
                patch.object(speech_core, "ensure_speech_helper_binary", return_value=fake_helper),
                patch.object(
                    speech_core,
                    "decode_audio_to_float32",
                    return_value=[0.0] * (4 * 16000),
                ),
                patch.object(
                    speech_core.subprocess,
                    "run",
                    return_value=SimpleNamespace(returncode=0, stdout=fake_stdout, stderr=""),
                ),
            ):
                engine = speech_core.MacOSSpeechEngine()
                srts = engine.transcribe_files(
                    video_files=[video],
                    locale="zh-TW",
                    on_device_only=True,
                    opencc_mode="none",
                    max_chars=15,
                )
                self.assertEqual(len(srts), 1)
                content = srts[0].read_text(encoding="utf-8")
                self.assertIn("00:00:00,200 -->", content)
                self.assertIn("00:00:03,800", content)
                self.assertIn("macOS", content)

    def test_parse_contextual_strings_and_engine_pass_through(self) -> None:
        import json
        from types import SimpleNamespace
        from unittest.mock import patch

        import whisper_macos_speech_core as speech_core

        terms = speech_core.parse_contextual_strings(
            "Whisper, OpenVINO，Apple Silicon、Kubernetes; Whisper\nPyInstaller"
        )
        self.assertEqual(terms, ["Whisper", "OpenVINO", "Apple Silicon", "Kubernetes", "PyInstaller"])

        captured_cmds: list[list[str]] = []
        captured_ctx_contents: list[str] = []

        def fake_run(cmd, capture_output=True, text=True):
            captured_cmds.append(list(cmd))
            if "--context-file" in cmd:
                ctx_idx = cmd.index("--context-file") + 1
                captured_ctx_contents.append(Path(cmd[ctx_idx]).read_text(encoding="utf-8"))
            return SimpleNamespace(
                returncode=0,
                stdout=json.dumps({"text": "使用 OpenVINO 與 Apple Silicon", "segments": []}),
                stderr="",
            )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "mixed.mp4"
            video.write_bytes(b"")
            fake_helper = root / "macos_speech_helper"
            fake_helper.write_bytes(b"")

            with (
                patch.object(speech_core, "ensure_speech_helper_binary", return_value=fake_helper),
                patch.object(speech_core, "decode_audio_to_float32", return_value=[0.0] * 16000),
                patch.object(speech_core.subprocess, "run", side_effect=fake_run),
            ):
                engine = speech_core.MacOSSpeechEngine()
                engine.transcribe_files(
                    video_files=[video],
                    locale="zh-TW",
                    contextual_strings="OpenVINO, Apple Silicon",
                )

        self.assertEqual(len(captured_cmds), 1)
        self.assertIn("--context-file", captured_cmds[0])
        self.assertEqual(captured_ctx_contents[0].splitlines(), ["OpenVINO", "Apple Silicon"])


if __name__ == "__main__":
    unittest.main()
