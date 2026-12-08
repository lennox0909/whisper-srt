#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

TAG=""
TITLE=""
NOTES_FILE="RELEASE_NOTES.md"
REBUILD=0
SKIP_INSTALL=0
DRAFT=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --tag)
      TAG="$2"
      shift 2
      ;;
    --title)
      TITLE="$2"
      shift 2
      ;;
    --notes-file)
      NOTES_FILE="$2"
      shift 2
      ;;
    --rebuild)
      REBUILD=1
      shift
      ;;
    --skip-install)
      SKIP_INSTALL=1
      shift
      ;;
    --draft)
      DRAFT=1
      shift
      ;;
    *)
      echo "[錯誤] 未知參數：$1"
      echo "用法：./publish_release_macos.sh [--tag v1.0.0] [--title \"標題\"] [--notes-file RELEASE_NOTES.md] [--rebuild] [--skip-install] [--draft]"
      exit 1
      ;;
  esac
done

echo "=== Whisper SRT macOS 本機 Build 發布至 GitHub Release ==="

# 1. 檢查 GitHub CLI (gh)
if ! command -v gh >/dev/null 2>&1; then
  echo "[錯誤] 找不到 GitHub CLI (gh)。請先執行：brew install gh && gh auth login"
  exit 1
fi

if ! gh auth status >/dev/null 2>&1; then
  echo "[錯誤] GitHub CLI 尚未登入，請先執行：gh auth login"
  exit 1
fi

# 2. 讀取 app_config.yml
PYTHON_BIN="$SCRIPT_DIR/venv/bin/python"
if [[ ! -x "$PYTHON_BIN" ]]; then
  PYTHON_BIN="$(command -v python3 || command -v python)"
fi

VERSION="$("$PYTHON_BIN" -c "from app_config import load_app_config; print(load_app_config('app_config.yml')['app']['version'])")"
APP_TITLE="$("$PYTHON_BIN" -c "from app_config import load_app_config; print(load_app_config('app_config.yml')['macos']['title'])")"
APP_NAME="$("$PYTHON_BIN" -c "from app_config import load_app_config; print(load_app_config('app_config.yml')['macos']['app_name'])")"

if [[ -z "$TAG" ]]; then
  if [[ "$VERSION" == v* ]]; then
    TAG="$VERSION"
  else
    TAG="v$VERSION"
  fi
fi

if [[ -z "$TITLE" ]]; then
  TITLE="$TAG — $APP_TITLE"
fi

ZIP_PATH="$SCRIPT_DIR/dist/${APP_NAME}-macOS-arm64.zip"

# 3. 若指定 --rebuild 或尚未產出壓縮檔，自動執行打包
if [[ "$REBUILD" -eq 1 || ! -f "$ZIP_PATH" ]]; then
  echo "正在建置 macOS 發布檔：$(basename "$ZIP_PATH") ..."
  if [[ "$SKIP_INSTALL" -eq 1 ]]; then
    "$SCRIPT_DIR/build_macos_app.sh" --skip-install
  else
    "$SCRIPT_DIR/build_macos_app.sh"
  fi
fi

if [[ ! -f "$ZIP_PATH" ]]; then
  echo "[錯誤] 找不到要上傳的發布檔：$ZIP_PATH"
  exit 1
fi

RESOLVED_NOTES="$SCRIPT_DIR/$NOTES_FILE"
if [[ ! -f "$RESOLVED_NOTES" ]]; then
  echo "[錯誤] 找不到版本說明檔案：$RESOLVED_NOTES"
  exit 1
fi

ZIP_SIZE="$(du -sh "$ZIP_PATH" | awk '{print $1}')"
echo ""
echo "發布資訊確認："
echo "  Tag   : $TAG"
echo "  Title : $TITLE"
echo "  Asset : $ZIP_PATH（約 $ZIP_SIZE）"
echo "  Notes : $RESOLVED_NOTES"
echo "  Draft : $DRAFT"
echo ""

# 4. 若該 Tag 的 Release 已存在（例如已先從 Windows 上傳 .exe），則附加／覆蓋上傳 macOS .zip；否則建立新 Release
if gh release view "$TAG" >/dev/null 2>&1; then
  echo "偵測到 Release $TAG 已存在，將附加／覆蓋上傳 macOS 發布檔..."
  gh release upload "$TAG" "$ZIP_PATH" --clobber
else
  echo "正在建立新的 GitHub Release：$TAG ..."
  CREATE_ARGS=("release" "create" "$TAG" "$ZIP_PATH" "--title" "$TITLE" "--notes-file" "$RESOLVED_NOTES")
  if [[ "$DRAFT" -eq 1 ]]; then
    CREATE_ARGS+=("--draft")
  fi
  gh "${CREATE_ARGS[@]}"
fi

echo ""
echo "發布完成！"
gh release view "$TAG" --json url --jq .url
