#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

SKIP_INSTALL=0
for arg in "$@"; do
  case "$arg" in
    --skip-install)
      SKIP_INSTALL=1
      ;;
    *)
      echo "[錯誤] 未知參數：$arg（支援：--skip-install）"
      exit 1
      ;;
  esac
done

echo "=== Whisper SRT (macOS Apple Silicon / MLX) 應用程式打包腳本 ==="

ARCH="$(uname -m)"
if [[ "$ARCH" != "arm64" ]]; then
  echo "[警告] 偵測到目前架構為 $ARCH（非 arm64）。建議於原生 Apple Silicon 終端機執行打包。"
fi

# 1. 確保已建立並啟用 Python 3.12 虛擬環境
if [[ ! -x "$SCRIPT_DIR/venv/bin/python" ]]; then
  echo "尚未找到 venv，將自動執行 ./setup_venv_macos.sh ..."
  "$SCRIPT_DIR/setup_venv_macos.sh"
  SKIP_INSTALL=1
fi

source "$SCRIPT_DIR/venv/bin/activate"
echo "目前使用 Python：$(python --version)"

# 2. 安裝相依與打包套件
if [[ "$SKIP_INSTALL" -eq 0 ]]; then
  echo "正在安裝 macOS MLX GUI 與 PyInstaller 套件..."
  python -m pip install --upgrade pip
  pip install -r "$SCRIPT_DIR/requirements-macos-mlx.txt"
fi

# 3. 讀取 app_config.yml 中的 macos.app_name
APP_NAME="$(python -c "from app_config import load_app_config; print(load_app_config('app_config.yml')['macos']['app_name'])" | tr -d '\r\n')"
if [[ -z "$APP_NAME" ]]; then
  APP_NAME="WhisperSRT-AppleSilicon"
fi

echo "正在使用 PyInstaller 打包 macOS 應用程式：${APP_NAME}.app ..."
pyinstaller --clean --noconfirm "$SCRIPT_DIR/mp4_to_srt_mlx_gui.spec"

APP_BUNDLE="$SCRIPT_DIR/dist/${APP_NAME}.app"
ZIP_PATH="$SCRIPT_DIR/dist/${APP_NAME}-macOS-arm64.zip"

if [[ ! -d "$APP_BUNDLE" ]]; then
  echo "[錯誤] 打包結束但找不到產出應用程式：$APP_BUNDLE"
  exit 1
fi

# 4. Apple Silicon (arm64) 需進行 ad-hoc 簽章
echo "正在對 ${APP_NAME}.app 進行 ad-hoc 簽章..."
codesign --force --deep --sign - "$APP_BUNDLE"

# 5. 使用 macOS 原生 ditto 壓縮為發布用 .zip（完整保留 .app 權限與結構）
rm -f "$ZIP_PATH"
echo "正在壓縮為發布檔：$(basename "$ZIP_PATH") ..."
ditto -c -k --sequesterRsrc --keepParent "$APP_BUNDLE" "$ZIP_PATH"

ZIP_SIZE="$(du -sh "$ZIP_PATH" | awk '{print $1}')"
echo ""
echo "打包完成！"
echo "macOS 應用程式：$APP_BUNDLE"
echo "發布壓縮檔    ：$ZIP_PATH（大小：約 $ZIP_SIZE）"
echo "提示：直接雙擊 .app 即可開啟，或執行 ./publish_release_macos.sh 發布至 GitHub Release。"
