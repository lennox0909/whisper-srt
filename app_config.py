from __future__ import annotations

import copy
import sys
from pathlib import Path
from typing import Any, Optional

DEFAULT_APP_CONFIG: dict[str, dict[str, str]] = {
    "app": {
        "window_title": "{title} v{version}",
        "title": "Whisper SRT 轉錄工具 — Intel GPU (OpenVINO)",
        "subtitle": "延續 mp4_to_srt_intel_gpu.py ｜ 支援 Intel 內顯 / Arc GPU (OpenVINO GenAI) 批次轉錄繁體中文 SRT 字幕",
        "version": "1.0.0",
    },
    "build": {
        "exe_name": "WhisperSRT-IntelGPU",
    },
    "macos": {
        "window_title": "{title} v{version}",
        "title": "Whisper SRT 轉錄工具 — Apple Silicon (MLX GPU)",
        "subtitle": "專為 macOS M 系列晶片打造 ｜ 支援 Metal GPU 加速、Finder 拖曳與批次轉錄繁體中文 SRT 字幕",
        "app_name": "WhisperSRT-AppleSilicon",
        "bundle_id": "com.lennox0909.whispersrt.mlx",
    },
}


def _parse_simple_yaml(text: str) -> dict[str, Any]:
    """輕量級備援 YAML 解析器（支援兩層 mapping，當環境未安裝 PyYAML 時使用）"""
    result: dict[str, Any] = {}
    current_section: Optional[str] = None

    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        indent = len(raw_line) - len(raw_line.lstrip(" "))
        if ":" not in stripped:
            continue

        key, _, val = stripped.partition(":")
        key = key.strip()
        val = val.strip()

        if val == "" and indent == 0:
            current_section = key
            result.setdefault(current_section, {})
            continue

        # 去除行尾註解（僅在非引號包圍時）
        if len(val) >= 2 and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
            val = val[1:-1]
        elif " #" in val:
            val = val.split(" #", 1)[0].strip()

        if indent > 0 and current_section is not None:
            result.setdefault(current_section, {})[key] = val
        else:
            current_section = None
            result[key] = val

    return result


def _load_yaml_text(text: str) -> dict[str, Any]:
    try:
        import yaml  # type: ignore[import-untyped]

        parsed = yaml.safe_load(text)
        return parsed if isinstance(parsed, dict) else {}
    except ImportError:
        return _parse_simple_yaml(text)


def resolve_config_path(config_path: Optional[str | Path] = None) -> Optional[Path]:
    """尋找 app_config.yml（支援 .exe / .app 同層外部覆寫、PyInstaller 內嵌與開發目錄）"""
    if config_path is not None:
        p = Path(config_path)
        return p if p.is_file() else None

    candidates: list[Path] = []
    if getattr(sys, "frozen", False):
        exe_path = Path(sys.executable).resolve()
        # Windows: .exe 同資料夾；macOS .app: Foo.app/Contents/MacOS/Foo -> parents[3] 為 .app 同資料夾
        candidates.append(exe_path.parent / "app_config.yml")
        if sys.platform == "darwin" and len(exe_path.parents) >= 4 and exe_path.parents[2].suffix == ".app":
            candidates.append(exe_path.parents[3] / "app_config.yml")
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "app_config.yml")

    candidates.append(Path(__file__).resolve().parent / "app_config.yml")

    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def load_app_config(config_path: Optional[str | Path] = None) -> dict[str, dict[str, str]]:
    """載入並合併預設值，回傳完整的應用程式設定字典"""
    cfg = copy.deepcopy(DEFAULT_APP_CONFIG)
    resolved = resolve_config_path(config_path)
    if resolved is None:
        return cfg

    try:
        raw = _load_yaml_text(resolved.read_text(encoding="utf-8"))
    except Exception:
        return cfg

    for section in ("app", "build", "macos"):
        sec_data = raw.get(section)
        if isinstance(sec_data, dict):
            for key, default_val in cfg[section].items():
                val = sec_data.get(key)
                if val is not None and str(val).strip() != "":
                    cfg[section][key] = str(val)
                else:
                    cfg[section][key] = default_val
    return cfg


def format_window_title(cfg: dict[str, dict[str, str]], section: str = "app") -> str:
    sec_cfg = cfg.get(section, cfg["app"])
    app_cfg = cfg["app"]
    template = sec_cfg.get("window_title", app_cfg.get("window_title", "{title} v{version}"))
    try:
        return template.format(
            title=sec_cfg.get("title", app_cfg.get("title", "")),
            version=app_cfg.get("version", ""),
            subtitle=sec_cfg.get("subtitle", app_cfg.get("subtitle", "")),
        )
    except Exception:
        return template
