# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller 打包設定檔：將 mp4_to_srt_intel_gpu_gui.py 打包為 Windows 單一執行檔 (WhisperSRT-IntelGPU.exe)
執行方式：
    pyinstaller --clean mp4_to_srt_intel_gpu_gui.spec
"""

import os
import sys

from PyInstaller.utils.hooks import collect_all

sys.path.insert(0, os.path.abspath("."))
from app_config import load_app_config

_cfg = load_app_config("app_config.yml")
EXE_NAME = _cfg["build"]["exe_name"]

datas = [
    ("app_config.yml", "."),
]
binaries = []
hiddenimports = [
    "app_config",
    "yaml",
    "whisper_intel_core",
    "opencc",
    "av",
    "numpy",
    "huggingface_hub",
    "certifi",
    "tkinterdnd2",
]

# 完整收集 OpenVINO / OpenVINO GenAI / Tokenizers / OpenCC 字典 / PyAV FFmpeg DLL / tkdnd
for pkg in (
    "openvino",
    "openvino_genai",
    "openvino_tokenizers",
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
    ["mp4_to_srt_intel_gpu_gui.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # 避免把同一個 venv 裡 NVIDIA/CPU 版 faster-whisper 的大型套件包進來
        "faster_whisper",
        "ctranslate2",
        "onnxruntime",
        "torch",
        "matplotlib",
        "scipy",
        "pytest",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name=EXE_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # 關閉 UPX 以避免破壞 OpenVINO C++ DLL 或觸發 Windows Defender 誤報
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # 純 GUI 視窗，不跳出黑色命令提示字元
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
