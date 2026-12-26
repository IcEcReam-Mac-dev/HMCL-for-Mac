#!/bin/bash
# 生成可上传到 GitHub Releases 的干净压缩包与 SHA256 校验文件。
# 压缩包根目录包含：应用 .app、LICENSE、NOTICE.md、licenses/OpenJFX-GPLv2-CE.txt。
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
STAGE="$DIST_DIR/.release-stage"
rm -rf "$STAGE"
rm -f "$ZIP" "$SHA"

echo ""
echo "打包 Release（含许可证与声明文件）..."
mkdir -p "$STAGE/licenses"
cp -R "$APP" "$STAGE/"
cp "$ROOT/LICENSE" "$STAGE/LICENSE"
cp "$ROOT/NOTICE.md" "$STAGE/NOTICE.md"
cp "$ROOT/licenses/OpenJFX-GPLv2-CE.txt" "$STAGE/licenses/OpenJFX-GPLv2-CE.txt"

# 用 zip 而非 ditto --keepParent，保证 .app 与许可文件同处压缩包根目录。
(cd "$STAGE" && zip -qry -X "$ZIP" . -x "*.DS_Store")

# 发布前硬性校验：缺少任何许可证/声明文件就不产出可上传包。
for required in \
  "LICENSE" \
  "NOTICE.md" \
  "licenses/OpenJFX-GPLv2-CE.txt"; do
  if ! unzip -Z1 "$ZIP" | grep -qx "$required"; then
    echo "错误：Release 包缺少必需文件 $required" >&2
    rm -f "$ZIP"
    exit 1
  fi
done
if unzip -Z1 "$ZIP" | grep -qE '(^|/)HMCL\.jar$'; then
  echo "  已确认包内含 HMCL.jar（GPLv3，详见 NOTICE.md）。"
fi

rm -rf "$STAGE"
(cd "$DIST_DIR" && shasum -a 256 "$(basename "$ZIP")" > "$(basename "$SHA")")

echo "完成："
ls -lh "$ZIP" "$SHA"
echo ""
echo "校验命令："
echo "  (cd dist && shasum -a 256 -c \"$(basename "$SHA")\")"
echo ""
echo "上传前请再次确认：仓库中不存在 data/、modpacks/、*.zip、accounts.json。"
