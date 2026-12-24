#!/bin/bash
# 生成可上传到 GitHub Releases 的干净压缩包与 SHA256 校验文件。
#
# 用法：
#   ./scripts/release.sh --from /Applications/HMCL.app
#   ./scripts/release.sh --vendor ./vendor

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP_NAME="${APP_NAME:-HMCL for Mac}"
APP_VERSION="${APP_VERSION:-3.16.4-lsfg1}"
BUILD_DIR="${BUILD_DIR:-$ROOT/build}"
DIST_DIR="${DIST_DIR:-$ROOT/dist}"
APP="$BUILD_DIR/$APP_NAME.app"

mkdir -p "$DIST_DIR"
bash "$ROOT/scripts/build.sh" "$@"

ZIP_NAME="${APP_NAME// /-}"
ZIP="$DIST_DIR/$ZIP_NAME-$APP_VERSION-arm64.zip"
SHA="$ZIP.sha256"
rm -f "$ZIP" "$SHA"

echo ""
echo "打包 Release..."
ditto -c -k --keepParent "$APP" "$ZIP"
shasum -a 256 "$ZIP" > "$SHA"

echo "完成："
ls -lh "$ZIP" "$SHA"
echo ""
echo "校验命令："
echo "  shasum -a 256 -c \"$SHA\""
echo ""
echo "上传前请再次确认：仓库中不存在 data/、modpacks/、*.zip、accounts.json。"
