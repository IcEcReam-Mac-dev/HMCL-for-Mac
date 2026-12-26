#!/bin/bash
# 构建干净的 HMCL for Mac.app 骨架（不含账号、存档、整合包）。
#
# 用法：
#   ./scripts/build.sh --from /Applications/HMCL.app      # 从本机已有安装提取上游素材
#   ./scripts/build.sh --vendor ./vendor                  # 从 vendor/ 目录读取上游素材
#
# 上游素材要求：
#   HMCL.jar（官方 3.16.4）
#   javafx/javafx-base-21.0.8-mac-aarch64.jar
#   javafx/javafx-graphics-21.0.8-mac-aarch64.jar
#   javafx/javafx-controls-21.0.8-mac-aarch64.jar
# 文件名必须与 src/hmcl_launcher.c 中硬编码的名称一致。

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP_NAME="${APP_NAME:-HMCL for Mac}"
APP_VERSION="${APP_VERSION:-3.16.4-lsfg2}"
BUILD_DIR="${BUILD_DIR:-$ROOT/build}"
VENDOR_DIR="${VENDOR_DIR:-$ROOT/vendor}"
APP="$BUILD_DIR/$APP_NAME.app"
FROM_APP=""
NATIVE_TITLEBAR=0

usage() {
  cat <<'EOF'
用法: build.sh [--from <已有 HMCL.app 路径> | --vendor <素材目录>] [--out <输出 .app 路径>] [--native-titlebar]

  --from PATH         从已有的 HMCL.app/Contents/Resources 只读提取 HMCL.jar 与 JavaFX
  --vendor DIR        从 DIR/HMCL.jar 与 DIR/javafx/*.jar 读取（默认 ./vendor）
  --out PATH          覆盖输出 .app 路径（默认 ./build/HMCL for Mac.app）
  --native-titlebar   打补丁启用 macOS 原生红绿灯（StageStyle.UNIFIED + 隐藏自绘按钮）
  -h, --help          显示帮助

环境变量：APP_NAME, APP_VERSION, BUILD_DIR, VENDOR_DIR, HMCL_JAVA_HOME
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --from)   FROM_APP="${2:?--from 需要路径}"; shift 2 ;;
    --vendor) VENDOR_DIR="${2:?--vendor 需要路径}"; shift 2 ;;
    --out)    APP="${2:?--out 需要路径}"; shift 2 ;;
    --native-titlebar) NATIVE_TITLEBAR=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "未知参数: $1" >&2; usage; exit 1 ;;
  esac
done

if [ "$(uname -s)" != "Darwin" ] || [ "$(uname -m)" != "arm64" ]; then
  echo "错误：本启动器仅支持 macOS arm64（内置 JavaFX 为 mac-aarch64）。" >&2
  exit 1
fi

if [ -n "$FROM_APP" ]; then
  RES="$FROM_APP/Contents/Resources"
  JAR_SRC="$RES/HMCL.jar"
  FX_SRC="$RES/javafx"
else
  JAR_SRC="$VENDOR_DIR/HMCL.jar"
  FX_SRC="$VENDOR_DIR/javafx"
fi

if [ ! -f "$JAR_SRC" ]; then
  echo "错误：找不到 $JAR_SRC" >&2
  echo "请用 --from 指定已安装的 HMCL.app，或把官方 HMCL.jar 放到 vendor/。" >&2
  exit 1
fi

FX_JARS=(
  "javafx-base-21.0.8-mac-aarch64.jar"
  "javafx-graphics-21.0.8-mac-aarch64.jar"
  "javafx-controls-21.0.8-mac-aarch64.jar"
)
for f in "${FX_JARS[@]}"; do
  if [ ! -f "$FX_SRC/$f" ]; then
    echo "错误：缺少内置 JavaFX 组件 $FX_SRC/$f" >&2
    exit 1
  fi
done

CONTENTS="$APP/Contents"
rm -rf "$APP"
mkdir -p "$CONTENTS/MacOS" "$CONTENTS/Resources/javafx" "$CONTENTS/Resources/data"

echo "[1/5] 编译原生启动器..."
if [ -n "${HMCL_JAVA_HOME:-}" ]; then
  echo "  注意：HMCL_JAVA_HOME 仅影响运行时，构建使用 clang。"
fi
CFLAGS=()
if [ "$NATIVE_TITLEBAR" = "1" ]; then
  CFLAGS+=(-DMACOS_NATIVE_TITLEBAR)
fi
clang -O2 -Wall -Wextra "${CFLAGS[@]}" -o "$CONTENTS/MacOS/$APP_NAME" "$ROOT/src/hmcl_launcher.c"

echo "[2/5] 生成 Info.plist..."
sed -e "s/__APP_NAME__/$APP_NAME/g" -e "s/__APP_VERSION__/$APP_VERSION/g" \
  "$ROOT/Info.plist" > "$CONTENTS/Info.plist"

echo "[3/5] 复制上游素材与图标..."
if [ "$NATIVE_TITLEBAR" = "1" ]; then
  echo "  应用 macOS 原生标题栏补丁..."
  python3 "$ROOT/scripts/patch_macos_titlebar.py" \
    --input "$JAR_SRC" --output "$BUILD_DIR/HMCL-native.jar" --style UNIFIED
  cp "$BUILD_DIR/HMCL-native.jar" "$CONTENTS/Resources/HMCL.jar"
  python3 "$ROOT/scripts/stamp_modified_jar.py" "$CONTENTS/Resources/HMCL.jar"
else
  cp "$JAR_SRC" "$CONTENTS/Resources/HMCL.jar"
fi
for f in "${FX_JARS[@]}"; do
  cp "$FX_SRC/$f" "$CONTENTS/Resources/javafx/$f"
done
cp "$ROOT/assets/hmcl.icns" "$CONTENTS/Resources/hmcl.icns"
cp "$ROOT/assets/hmcl.png" "$CONTENTS/Resources/hmcl.png"

# 许可证与声明随应用本体一起分发，避免只拿到 .app 时丢失许可文本。
mkdir -p "$CONTENTS/Resources/licenses"
cp "$ROOT/LICENSE" "$CONTENTS/Resources/licenses/LICENSE"
cp "$ROOT/NOTICE.md" "$CONTENTS/Resources/licenses/NOTICE.md"
cp "$ROOT/licenses/OpenJFX-GPLv2-CE.txt" "$CONTENTS/Resources/licenses/OpenJFX-GPLv2-CE.txt"

echo "[4/5] 隐私与体积自检..."
# 确保构建产物不含任何运行时数据、账号、整合包
if find "$CONTENTS/Resources/data" -mindepth 1 -print -quit | grep -q .; then
  echo "错误：data/ 非空，已中止（禁止把个人数据打进发布包）。" >&2
  exit 1
fi
for forbidden in accounts.json user-account-private-data.json "modpacks"; do
  if find "$APP" -name "$forbidden" -print -quit | grep -q .; then
    echo "错误：检测到敏感文件 $forbidden，已中止。" >&2
    exit 1
  fi
done
echo "  干净：仅包含启动器骨架，无账号/存档/整合包。"

echo "[5/5] ad-hoc 签名（保留 DYLD 注入能力，不启用 hardened runtime）..."
codesign --force --deep --sign - "$APP" >/dev/null 2>&1
codesign --verify --deep --strict "$APP" 2>&1 | sed 's/^/  /'

echo ""
echo "构建完成：$APP"
du -sh "$APP"
echo ""
echo "诊断测试（数据目录指向临时位置，避免在 .app 内留下运行痕迹）："
rm -rf "$BUILD_DIR/.launcher-check-data"
HMCL_DATA_DIR="$BUILD_DIR/.launcher-check-data" "$CONTENTS/MacOS/$APP_NAME" --launcher-check || true
rm -rf "$BUILD_DIR/.launcher-check-data"
echo ""
echo "提示：若从网络下载后被 Gatekeeper 拦截，执行："
echo "  xattr -cr \"$APP\""
