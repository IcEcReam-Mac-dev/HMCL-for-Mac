# HMCL-LSFGMac

基于 [Hello Minecraft! Launcher](https://github.com/HMCL-dev/HMCL) 3.16.4 的 macOS arm64 定制打包，附带一个自研原生启动器，用于让 MetalFrame / LSFG 的 `DYLD_INSERT_LIBRARIES` 注入能够穿透到 HMCL 及其派生的游戏进程。

> **非官方构建**：本仓库不是 HMCL 官方仓库，也不分发上游 `HMCL.jar`、JavaFX、整合包、游戏资源或任何账号数据。请按 [许可与致谢](NOTICE.md) 使用。

## 为什么需要一个原生启动器

原本的启动脚本是 `/bin/bash`。`/bin/bash` 是受 SIP 保护的系统二进制，macOS 在 `exec` 时会清空所有 `DYLD_*` 环境变量，导致 MetalFrame 的 `liblsfg_metal.dylib` 注入无法传给 HMCL 和游戏进程。

`src/hmcl_launcher.c` 编译出的 Mach-O 可执行文件不是受保护的系统二进制，也未启用 Hardened Runtime，因此 `exec` 时完整保留 `DYLD_INSERT_LIBRARIES`，注入链路可以一路抵达游戏。

### 启动器功能

- 优先 Java 21（与内置 JavaFX 21.0.8 匹配），其次使用 `/usr/libexec/java_home` 探测
- Java 21 + arm64 时通过 `--module-path` 挂载内置 JavaFX，跳过 HMCL 自补丁
- 单实例保护（`flock`，`HMCL_ALLOW_MULTI=1` 可绕过）
- 日志写入 `<data>/.hmcl/logs/launcher.log`，超过 1 MB 轮转为 `.1`
- 转发 `SIGTERM` / `SIGINT` 给子进程；HMCL 窗口关闭后等待游戏进程结束再退出，避免插帧会话提前中断
- 诊断参数：`--launcher-check`（打印环境）、`--env-probe`（验证注入是否抵达 java）

## 目录结构

```
.
├── Info.plist                 # 改名后的 Bundle 元数据模板
├── LICENSE                    # GPLv3 全文 + 上游第 7 条附加条款
├── NOTICE.md                  # 上游与第三方组件致谢
├── src/hmcl_launcher.c        # 自研原生启动器（GPLv3）
├── assets/                    # 图标（来自上游 HMCL）
├── scripts/build.sh                  # 生成干净 .app 骨架 + ad-hoc 签名 + 隐私自检
├── scripts/release.sh                # 生成 Release zip 与 SHA256
└── scripts/patch_macos_titlebar.py   # macOS 原生红绿灯补丁（可选）
```

`vendor/`、`build/`、`dist/`、`data/`、`modpacks/` 均由 `.gitignore` 排除，**不要提交**。

## 构建

需要 macOS arm64 与 Xcode Command Line Tools（`clang`、`codesign`、`ditto`）。

**方式 A：从本机已有的 HMCL.app 提取上游素材（最快）**

```bash
./scripts/build.sh --from /Applications/HMCL.app
```

该操作只读访问 `/Applications/HMCL.app`，不会修改或删除其中的任何数据。

**方式 B：自行准备官方素材**

```bash
mkdir -p vendor/javafx
# 将官方 HMCL.jar 3.16.4 放到 vendor/HMCL.jar
# 将 OpenJFX 21.0.8 mac-aarch64 的 base/graphics/controls 三个 jar 放到 vendor/javafx/
./scripts/build.sh --vendor ./vendor
```

JavaFX 文件名必须与 `src/hmcl_launcher.c` 中一致：

- `javafx-base-21.0.8-mac-aarch64.jar`
- `javafx-graphics-21.0.8-mac-aarch64.jar`
- `javafx-controls-21.0.8-mac-aarch64.jar`

**生成可上传的 Release 包**

```bash
./scripts/release.sh --from /Applications/HMCL.app
```

输出约 18 MB 的 `dist/HMCL-LSFGMac-3.16.4-lsfg1-arm64.zip` 及 `.sha256` 校验文件。

## macOS 原生标题栏（红绿灯）

HMCL 3.16.4 在 `Decorator` 构造函数中写死了 `StageStyle.UNDECORATED`，窗口完全不用系统装饰，因此 macOS 上不会显示左上角红绿灯，且设置里没有对应开关。

加 `--native-titlebar` 即可启用原生红绿灯：

```bash
./scripts/build.sh --from /Applications/HMCL.app --native-titlebar
# 或生成对应的 Release 包：
./scripts/release.sh --from /Applications/HMCL.app --native-titlebar
```

补丁原理（`scripts/patch_macos_titlebar.py`）：

1. **原生红绿灯**：主窗口样式被两处设死——`Decorator` 的 `StageStyle.UNDECORATED` 与 `Controllers.initialize` 的 `StageStyle.TRANSPARENT`（后者覆盖前者）。补丁在常量池末尾追加 `UNIFIED`，并把这两个 `StageStyle` 字段引用重定向过去（不改任何现有 Utf8 常量，避免误伤共用的 `Color.TRANSPARENT`）。
2. **壁纸铺满**：`DecoratorSkin.lambda$new$6` 计算壁纸高度时会减去标题栏高度，补丁把取标题栏高度的字节码换成 `dconst_0`，让壁纸铺满整个窗口。
3. **圆角**：`DecoratorSkin` 构造函数给内容层设了 8px 自绘圆角，补丁把 `setArcWidth/setArcHeight` 的参数改为 0，交给 macOS 原生窗口圆角接管。
4. **CSS 样式**（追加到 `assets/css/root.css`）：彻底禁用 HMCL 自绘的右上角窗口按钮（尺寸归零 + `visibility: hidden` + 鼠标穿透，避免误触）；标题栏透明露出壁纸、内容区盖半透明磨砂白雾形成分隔；隐藏重复标题文字，保留二级页面的返回/刷新按钮；去掉黑边阴影。
5. **完整性校验**：编译时定义 `MACOS_NATIVE_TITLEBAR`，启动器自动追加 `-Dhmcl.self_integrity_check.disable=true`，跳过修改后的 jar 本体校验。

若希望用完整系统标题栏（含系统标题文字）而非融合式标题栏，可运行 `python3 scripts/patch_macos_titlebar.py --input ... --output ... --style DECORATED`。

## 安装与首次运行

```bash
cp -R build/HMCL-LSFGMac.app /Applications/
xattr -cr "/Applications/HMCL-LSFGMac.app"   # ad-hoc 签名未公证，需移除隔离属性
open "/Applications/HMCL-LSFGMac.app"
```

首次启动会自动创建 `Contents/Resources/data`（`.hmcl`、`hmcl-user`、`.minecraft`）。

## 环境变量

| 变量 | 作用 |
| --- | --- |
| `HMCL_JAVA_HOME` | 指定 JDK 目录，优先于自动探测 |
| `HMCL_DATA_DIR` | 覆盖 HMCL 实例数据目录 |
| `HMCL_ALLOW_MULTI` | 设为 `1` 时绕过单实例锁 |
| `DYLD_INSERT_LIBRARIES` | 注入库路径，由启动器完整透传给 Java 与游戏进程 |
| `LSFGM_ENV` | 仅记录到启动器日志，便于排查插帧环境 |

## 已知限制

- **仅支持 macOS arm64 + Java 21**：内置 JavaFX 21.0.8 为 `mac-aarch64`，且按固定文件名挂载。
- **数据目录默认在 `/Applications/HMCL-LSFGMac.app/Contents/Resources/data`**：普通用户可能没有 `/Applications` 写权限。可用 `HMCL_DATA_DIR` 指向可写目录（如 `~/Library/Application Support/HMCL-LSFGMac/.hmcl`）；注意游戏目录路径在配置中按工作目录解析，因此需保证 `.minecraft` 与数据目录的父级关系正确。
- **签名与公证**：为保留 DYLD 注入，`codesign` 使用 ad-hoc 签名且未启用 Hardened Runtime，无法通过 Apple 公证；用户需手动执行 `xattr -cr`。
- **Java 探测**：源码内优先检查本机 Zulu 路径，其他 JDK 通过 `/usr/libexec/java_home` 兜底。
- **源码待改进项**：`alert_msg` 未转义 osascript 字符串中的引号；`--env-probe` 的 argv[0] 写死 `"java"`；退出前 `pgrep -f gameDir` 轮询最多 12 小时，可能误匹配其他进程；`spawn_wait` 函数未使用，编译时会有一条 `-Wunused-function` 警告（不影响运行）。

## 许可

本项目按 [GPLv3 + 上游第 7 条附加条款](LICENSE) 授权。修改再分发时请继续调整软件名称或版本号，并保留上游版权声明，详见 [NOTICE.md](NOTICE.md)。

## 发布前检查清单

- [ ] `git status` 中无 `data/`、`modpacks/`、`vendor/`、`*.zip`、`accounts.json`
- [ ] `git remote -v` 指向你自己的 GitHub 仓库后再 `git push`
- [ ] Release 资产只上传 `dist/*.zip` 与其 `.sha256`，并附上游 HMCL 与 OpenJFX 的许可说明
