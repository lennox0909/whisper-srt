#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

FORCE=0
WITH_MLX=0
for arg in "$@"; do
  case "$arg" in
    --force)
      FORCE=1
      ;;
    --mlx)
      WITH_MLX=1
      ;;
    *)
      echo "[錯誤] 未知參數：$arg（支援：--force、--mlx）"
      exit 1
      ;;
  esac
done

echo "=== Whisper SRT macOS 環境安裝腳本（預設使用 macOS 系統內建語音模型） ==="

ARCH="$(uname -m)"
if [[ "$ARCH" != "arm64" ]]; then
  echo "[警告] 偵測到目前架構為 $ARCH（非 arm64）。"
  echo "       若你使用的是 M 系列 Mac，請確認終端機未開啟 Rosetta 2 模式。"
fi

# 1. 檢查 swiftc（Xcode Command Line Tools）並編譯 macOS 系統內建語音輔助程式
if ! command -v swiftc >/dev/null 2>&1; then
  echo "[錯誤] 找不到 swiftc 編譯器。"
  echo "請先執行：xcode-select --install"
  exit 1
fi

echo "正在編譯 macOS 內建語音辨識輔助程式 (macos_speech_helper)..."
swiftc -O "$SCRIPT_DIR/macos_speech_helper.swift" -o "$SCRIPT_DIR/macos_speech_helper"
chmod +x "$SCRIPT_DIR/macos_speech_helper"

# 2. 尋找 Python 3.12（優先 Homebrew / python3.12）
PYTHON_BIN=""
for candidate in \
  "/opt/homebrew/opt/python@3.12/bin/python3.12" \
  "/opt/homebrew/bin/python3.12" \
  "$(command -v python3.12 || true)" \
  "$(command -v python3 || true)"; do
  if [[ -n "$candidate" && -x "$candidate" ]]; then
    if "$candidate" --version 2>&1 | grep -q "Python 3\.12"; then
      PYTHON_BIN="$candidate"
      break
    fi
  fi
done

if [[ -z "$PYTHON_BIN" ]]; then
  echo "[錯誤] 找不到 Python 3.12。"
  echo "請先透過 Homebrew 安裝 Python 3.12 與 Tk 介面支援："
  echo "  brew install python@3.12 python-tk@3.12"
  exit 1
fi

echo "使用 Python：$PYTHON_BIN ($("$PYTHON_BIN" --version))"

# 3. 建立虛擬環境
VENV_DIR="$SCRIPT_DIR/venv"
if [[ "$FORCE" -eq 1 && -d "$VENV_DIR" ]]; then
  echo "偵測到 --force，將清除既有 venv 重建..."
  rm -rf "$VENV_DIR"
fi

if [[ ! -x "$VENV_DIR/bin/python" ]]; then
  echo "正在建立 Python 3.12 虛擬環境：$VENV_DIR ..."
  "$PYTHON_BIN" -m venv "$VENV_DIR"
else
  echo "已存在虛擬環境：$VENV_DIR（如需重建可執行 ./setup_venv_macos.sh --force）"
fi

# 4. 安裝相依套件
source "$VENV_DIR/bin/activate"
python -m pip install --upgrade pip
if [[ "$WITH_MLX" -eq 1 ]]; then
  echo "正在安裝 MLX Whisper 相依套件 (requirements-macos-mlx.txt)..."
  pip install -r "$SCRIPT_DIR/requirements-macos-mlx.txt"
else
  echo "正在安裝 macOS 系統內建語音模式精簡套件 (requirements-macos.txt)..."
  pip install -r "$SCRIPT_DIR/requirements-macos.txt"
fi

# 5. 檢查 tkinter 是否可用
if python -c "import tkinter" >/dev/null 2>&1; then
  echo "[正常] tkinter 已就緒，可啟動圖形介面。"
else
  echo "[提醒] 目前 Python 未啟用 tkinter（CLI 版仍可正常使用）。"
  echo "       若要使用圖形介面，請執行：brew install python-tk@3.12"
fi

echo ""
echo "=== 安裝完成！ ==="
echo "啟用虛擬環境："
echo "  source venv/bin/activate"
echo ""
echo "啟動 macOS 圖形介面（使用系統內建語音模型，免下載權重）："
echo "  python mp4_to_srt_macos_gui.py"
echo ""
echo "或使用命令列轉錄（支援單檔或整個資料夾）："
echo "  python mp4_to_srt_macos.py \"/path/to/video.mp4\""
