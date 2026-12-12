# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller 打包設定檔：將 mp4_to_srt_mlx_gui.py 打包為 macOS Apple Silicon (arm64) 獨立應用程式 (.app)
執行方式：
    pyinstaller --clean --noconfirm mp4_to_srt_mlx_gui.spec
"""

import os
import sys

from PyInstaller.utils.hooks import collect_all

sys.path.insert(0, os.path.abspath("."))
from app_config import load_app_config

_cfg = load_app_config("app_config.yml")
APP_NAME = _cfg["macos"]["app_name"]
APP_VERSION = _cfg["app"]["version"]
BUNDLE_ID = _cfg["macos"]["bundle_id"]

datas = [
    ("app_config.yml", "."),
]
binaries = []
hiddenimports = [
    "app_config",
    "yaml",
    "whisper_intel_core",
    "whisper_mlx_core",
    "mlx",
    "mlx_whisper",
    "scipy.signal",
    "opencc",
    "av",
    "numpy",
    "huggingface_hub",
    "certifi",
    "tkinterdnd2",
]

# 完整收集 MLX（含 mlx.metallib Metal GPU 著色器與 libmlx.dylib）、OpenCC 字典、PyAV、tkdnd
for pkg in (
    "mlx",
    "mlx_whisper",
    "tiktoken",
    "tiktoken_ext",
    "opencc",
    "av",
    "certifi",
    "tkinterdnd2",
):
    try:
        pkg_datas, pkg_binaries, pkg_hiddenimports = collect_all(pkg)
        datas += pkg_datas
        binaries += pkg_binaries
        hiddenimports += pkg_hiddenimports
    except Exception:
        pass

block_cipher = None

a = Analysis(
    ["mp4_to_srt_mlx_gui.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "openvino",
        "openvino_genai",
        "faster_whisper",
        "ctranslate2",
        "onnxruntime",
        "torch",
        "matplotlib",
        "pytest",
    ],
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch="arm64",
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=APP_NAME,
)

app = BUNDLE(
    coll,
    name=f"{APP_NAME}.app",
    icon=None,
    bundle_identifier=BUNDLE_ID,
    info_plist={
        "CFBundleShortVersionString": APP_VERSION,
        "CFBundleVersion": APP_VERSION,
        "NSHighResolutionCapable": True,
    },
)
