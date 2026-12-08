#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== Whisper SRT macOS (Apple Silicon / MLX) 環境安裝腳本 ==="

ARCH="$(uname -m)"
if [[ "$ARCH" != "arm64" ]]; then
  echo "[警告] 偵測到目前架構為 $ARCH（非 arm64）。"
  echo "       若你使用的是 M 系列 Mac，請確認終端機未開啟 Rosetta 2 模式（使用原生 arm64 終端機）。"
fi

# 1. 尋找 Python 3.12（優先 Homebrew / python3.12）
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

# 2. 建立虛擬環境（若傳入 --force 則強制重建）
VENV_DIR="$SCRIPT_DIR/venv"
if [[ "${1:-}" == "--force" && -d "$VENV_DIR" ]]; then
  echo "偵測到 --force，將清除既有 venv 重建..."
  rm -rf "$VENV_DIR"
fi

if [[ ! -x "$VENV_DIR/bin/python" ]]; then
  echo "正在建立 Python 3.12 虛擬環境：$VENV_DIR ..."
  "$PYTHON_BIN" -m venv "$VENV_DIR"
else
  echo "已存在虛擬環境：$VENV_DIR（如需重建可執行 ./setup_venv_macos.sh --force）"
fi

# 3. 安裝相依套件
source "$VENV_DIR/bin/activate"
python -m pip install --upgrade pip
pip install -r "$SCRIPT_DIR/requirements-macos-mlx.txt"

# 4. 檢查 tkinter 是否可用（供 GUI 啟動）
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
echo "啟動 macOS 圖形介面（支援拖曳檔案／資料夾）："
echo "  python mp4_to_srt_mlx_gui.py"
echo ""
echo "或使用命令列轉錄（支援單檔或整個資料夾）："
echo "  python mp4_to_srt_mlx.py \"/path/to/video.mp4\""
