# HMCL for Mac

[English](README.md) | **简体中文**

[Hello Minecraft! Launcher](https://github.com/HMCL-dev/HMCL) 3.16.4 的**非官方 macOS arm64 定制构建**，核心是一个自定义原生启动器：让 MetalFrame / LSFG 的 `DYLD_INSERT_LIBRARIES` 注入从启动一路存活到 Minecraft 游戏进程。

> **非官方构建**：本仓库不是 HMCL 官方仓库。构建出的 Release 包**确实包含** `HMCL.jar`（上游 3.16.4；使用 `--native-titlebar` 时为修改过 UI 的构建）和三个 OpenJFX 21.0.8 jar，并随附对应许可证文本；Release 不含整合包、游戏资源、账号数据或任何帧生成库。准确清单、修改说明与源码要约见 [NOTICE.md](NOTICE.md)。

## 与 MetalFrame / LSFG（帧生成）的关系

**LSFG**（Lossless Scaling Frame Generation）通过生成中间帧来提高游戏的观感帧率。在 Apple Silicon macOS 上，基于 Metal 的实现 **MetalFrame** 提供 `liblsfg_metal.dylib`，在游戏进程启动时通过 `DYLD_INSERT_LIBRARIES` 注入。

HMCL 本身与帧生成无关——它只是启动 Java 的启动器，Java 再启动 Minecraft。于是**注入链**成了全部问题所在：

```
MetalFrame / LSFG  ──(DYLD_INSERT_LIBRARIES=liblsfg_metal.dylib)──▶  HMCL for Mac（原生启动器）
                                                                       └─▶ exec java
                                                                             └─▶ Minecraft (Metal)
                                                                                   ▲ dylib 在这里被加载
```

要让帧生成生效，`DYLD_INSERT_LIBRARIES` 必须挺过从 app 入口到游戏进程的**每一次** `exec`。只要中间任何一个二进制把 `DYLD_*` 变量清掉，dylib 就到不了 Minecraft，LSFG 完全没有效果——哪怕你在启动前已经把变量设好了。

本构建的存在就是为了让这条链不断。它不捆绑也不修改帧生成库，也不为了注入去改 `HMCL.jar`；它只是把 app 的启动入口换成一个能保留环境变量的原生可执行文件。可选的 `--native-titlebar` 构建会修改 `HMCL.jar` 中仅涉及界面的类（详见 [NOTICE.md](NOTICE.md)），这类发布包的 jar 内会带有 `META-INF/MODIFIED-NOTICE.txt` 修改声明。

## 为什么不用官方 HMCL.app？

官方 macOS HMCL 3.16.4 通过 `/bin/bash` 脚本启动 Java。`/bin/bash` 是**受 SIP 保护的系统二进制**：macOS 在 `exec` 它时，动态加载器会出于安全原因清掉所有 `DYLD_*` 环境变量。所以如果你在打开官方 app 之前设置了 `DYLD_INSERT_LIBRARIES`，bash 会在第一跳就把它丢掉——HMCL 以及 Java / Minecraft 子进程都见不到 `liblsfg_metal.dylib`，MetalFrame / LSFG 无法注入游戏。

`HMCL for Mac` 把这个入口换成由 `src/hmcl_launcher.c` 编译出的 Mach-O 二进制：

| | 官方 HMCL.app | HMCL for Mac |
| --- | --- | --- |
| 启动入口 | `/bin/bash` 脚本（受 SIP 保护） | 自行编译的 Mach-O（非系统二进制，无 Hardened Runtime） |
| `DYLD_INSERT_LIBRARIES` | 在 `exec` 时被清除 | 完整继承，穿过 `exec` 传给 Java 和 Minecraft |
| 帧生成注入 | 第一跳就断了 | 能到达游戏进程 |
| 可验证性 | 无 | `--launcher-check` / `--env-probe` + 启动器日志 |
| macOS 原生标题栏 | 3.16.4 中不可用 | 可选的 `--native-titlebar` 补丁 |
| `HMCL.jar` / 数据布局 | 上游 3.16.4 | 相同布局，干净的骨架，不含账号与存档 |

**实际优势**

- **注入链完整且可验证**：`fork()` + `execv()` 把完整环境传给 Java。`--launcher-check` 打印当前的 `DYLD_INSERT_LIBRARIES` 与 `LSFGM_ENV`；`--env-probe` 用完整环境跑一次 `java -version`，确认注入库确实加载进了 Java。Java 探测与 `/usr/libexec/java_home` 探测则刻意使用最小环境，避免把注入库加载进辅助进程。
- **保持 HMCL 可用且不为注入改动**：`HMCL.jar`、配置格式和数据布局（`.hmcl`、`hmcl-user`、`.minecraft`）保持兼容，因此已有的 HMCL 设置继续可用，启动入口也可以随时换回官方版。使用 `--native-titlebar` 时仅修改 UI 相关类和 `root.css`（详见 [NOTICE.md](NOTICE.md)）。
- **签名方式为注入让路**：ad-hoc 签名，不启用 Hardened Runtime，也不做公证——这是 `DYLD_INSERT_LIBRARIES` 能工作的代价（所以安装步骤里要手动 `xattr -cr`）。
- **会话感知的退出**：HMCL 窗口关闭后，启动器会等待游戏进程退出再退出（最长 12 小时），避免 MetalFrame 把启动器退出误判为游戏会话结束而切断帧生成。
- **macOS 原生打磨（可选）**：`--native-titlebar` 启用系统红绿灯按钮、铺满的壁纸与原生窗口圆角。Java 21 + 捆绑的 JavaFX 21.0.8（aarch64）、单实例锁（`flock`，可用 `HMCL_ALLOW_MULTI=1` 绕过）、日志轮转（`<data>/.hmcl/logs/launcher.log`，超过 1 MB 转为 `.1`）以及 `SIGTERM` / `SIGINT` 转发都是标配。

**如何带着帧生成启动**

在启动 app 的可执行文件之前设置变量（Finder 和 `open` 不会把 shell 环境变量传给已打包的 app）：

```bash
DYLD_INSERT_LIBRARIES="/path/to/liblsfg_metal.dylib" \
  "/Applications/HMCL for Mac.app/Contents/MacOS/HMCL for Mac"
```

库路径以及 `LSFGM_ENV` 的取值请按你的 MetalFrame / LSFG 安装说明填写。`LSFGM_ENV` 会被启动器记录下来便于排查；启动器本身不解析它。

## 仓库结构

```
.
├── Info.plist                         # 改名后的 bundle 元数据模板
├── LICENSE                            # GPLv3 全文 + 上游第 7 条附加条款
├── NOTICE.md                          # 上游与第三方致谢
├── src/hmcl_launcher.c                # 自定义原生启动器（GPLv3）
├── assets/                            # 图标（来自上游 HMCL）
├── scripts/build.sh                   # 生成干净的 .app 骨架 + ad-hoc 签名 + 隐私检查
├── scripts/release.sh                 # 生成 Release zip 与 SHA256
└── scripts/patch_macos_titlebar.py    # 可选的 macOS 原生标题栏补丁
```

`vendor/`、`build/`、`dist/`、`data/` 和 `modpacks/` 已被 `.gitignore` 排除——**不要提交它们**。

## 构建

需要 macOS arm64 与 Xcode Command Line Tools（`clang`、`codesign`、`ditto`）。

**方式 A：从本机已有的 HMCL.app 提取上游资源（最快）**

```bash
./scripts/build.sh --from /Applications/HMCL.app
```

这只会读取 `/Applications/HMCL.app`，不会修改或删除其中任何内容。

**方式 B：自行提供官方资源**

```bash
mkdir -p vendor/javafx
# 把官方 HMCL.jar 3.16.4 放到 vendor/HMCL.jar
# 把 OpenJFX 21.0.8 mac-aarch64 的 base/graphics/controls jar 放进 vendor/javafx/
./scripts/build.sh --vendor ./vendor
```

JavaFX 文件名必须与 `src/hmcl_launcher.c` 中写死的名称一致：

- `javafx-base-21.0.8-mac-aarch64.jar`
- `javafx-graphics-21.0.8-mac-aarch64.jar`
- `javafx-controls-21.0.8-mac-aarch64.jar`

**生成可上传的 Release 包**

```bash
./scripts/release.sh --from /Applications/HMCL.app
```

输出 `dist/HMCL-for-Mac-3.16.4-lsfg1-arm64.zip`（约 18 MB）以及一个 `.sha256` 校验文件。

## macOS 原生标题栏（红绿灯按钮）

HMCL 3.16.4 在 `Decorator` 构造函数中把 `StageStyle.UNDECORATED` 写死，因此窗口没有系统装饰：macOS 红绿灯按钮不存在，也没有设置项可以打开。

加上 `--native-titlebar` 即可启用原生红绿灯：

```bash
./scripts/build.sh --from /Applications/HMCL.app --native-titlebar
# 或构建对应的 Release 包：
./scripts/release.sh --from /Applications/HMCL.app --native-titlebar
```

`scripts/patch_macos_titlebar.py` 的工作方式：

1. **原生红绿灯**：主窗口样式在两处被写死——`Decorator` 中的 `StageStyle.UNDECORATED`，以及 `Controllers.initialize` 中的 `StageStyle.TRANSPARENT`（后者会覆盖前者）。补丁把 `UNIFIED` 追加进常量池，并把两处 `StageStyle` 字段引用都指向它（不修改任何已有的 Utf8 常量，避免误伤共享的 `Color.TRANSPARENT`）。
2. **铺满的壁纸**：`DecoratorSkin.lambda$new$6` 会从壁纸高度中减去标题栏高度；补丁把这段标题栏高度字节码替换为 `dconst_0`，让壁纸铺满整个窗口。
3. **圆角**：`DecoratorSkin` 的构造函数给内容层设置了 8px 自定义圆角；补丁把 `setArcWidth` / `setArcHeight` 的参数改为 0，交给 macOS 原生窗口圆角处理。
4. **CSS 样式**（追加到 `assets/css/root.css`）：完全禁用 HMCL 自定义的右上角窗口按钮（尺寸归零 + `visibility: hidden` + 鼠标穿透，防止误触）；让标题栏透明以露出壁纸，并在内容区叠一层半透明毛玻璃白色作为分隔；隐藏重复的标题文字，同时保留子页面的返回 / 刷新按钮；去掉深色边框阴影。
5. **完整性校验**：以 `MACOS_NATIVE_TITLEBAR` 编译时，启动器会自动追加 `-Dhmcl.self_integrity_check.disable=true`，跳过对被补丁 jar 的完整性校验。

如果想用完整的系统标题栏（含系统标题）而不是统一标题栏，可以运行 `python3 scripts/patch_macos_titlebar.py --input ... --output ... --style DECORATED`。

## 安装与首次运行

```bash
cp -R "build/HMCL for Mac.app" /Applications/
xattr -cr "/Applications/HMCL for Mac.app"   # ad-hoc 签名、未公证：去掉隔离属性
open "/Applications/HMCL for Mac.app"
```

首次启动时会自动创建 `Contents/Resources/data`（`.hmcl`、`hmcl-user`、`.minecraft`）。

## 环境变量

| 变量 | 用途 |
| --- | --- |
| `HMCL_JAVA_HOME` | 指定 JDK 目录，优先于自动探测 |
| `HMCL_DATA_DIR` | 覆盖 HMCL 实例数据目录 |
| `HMCL_ALLOW_MULTI` | 设为 `1` 绕过单实例锁 |
| `DYLD_INSERT_LIBRARIES` | MetalFrame / LSFG 注入库路径（例如 `liblsfg_metal.dylib`）；会被 Java 与游戏进程完整继承——这是本构建的核心 |
| `LSFGM_ENV` | 由启动器记录，用于排查帧生成配置；启动器本身不解析 |

## 已知限制

- **仅支持 macOS arm64 + Java 21**：捆绑的 JavaFX 21.0.8 是 `mac-aarch64`，并按固定文件名挂载。
- **默认数据目录是 `/Applications/HMCL for Mac.app/Contents/Resources/data`**：普通用户可能没有 `/Applications` 的写权限。用 `HMCL_DATA_DIR` 指向可写目录（例如 `~/Library/Application Support/HMCL for Mac/.hmcl`）；注意游戏目录路径是相对工作目录解析的，所以要保持 `.minecraft` 与数据目录之间正确的父子关系。
- **签名与公证**：为了保留 `DYLD_INSERT_LIBRARIES` 注入，`codesign` 使用不带 Hardened Runtime 的 ad-hoc 签名，无法通过 Apple 公证；用户必须手动执行 `xattr -cr`。不要用 Hardened Runtime 重新签名，否则注入链会再次断掉。
- **Java 探测**：源码会先检查本地 Zulu 路径，再回退到 `/usr/libexec/java_home`。
- **源码中的待办**：`alert_msg` 没有转义 osascript 字符串中的引号；`--env-probe` 把 `"java"` 写死为 `argv[0]`；退出前基于 `pgrep -f gameDir` 的轮询最长可能运行 12 小时，且可能匹配到无关进程；`spawn_wait` 未被使用，编译时会产生一条 `-Wunused-function` 警告（无害）。

## 许可

遵循 [GPLv3 + 上游第 7 条附加条款](LICENSE)。由 `scripts/release.sh` 生成的 Release 包会包含 `HMCL.jar`、OpenJFX jar、`LICENSE`、`NOTICE.md` 与 `licenses/OpenJFX-GPLv2-CE.txt`；被修改的 jar 内含 `META-INF/MODIFIED-NOTICE.txt`。再分发修改版时，请继续调整软件名称或版本号并保留上游版权声明；修改详情与书面源码要约见 [NOTICE.md](NOTICE.md)。此前发布的 `3.16.4-lsfg1` 包早于本打包规范，重新发布前必须用脚本重建。

## 发版前检查清单

- [ ] `git status` 中没有 `data/`、`modpacks/`、`vendor/`、`*.zip` 或 `accounts.json`
- [ ] `git push` 之前，`git remote -v` 指向你自己的 GitHub 仓库
- [ ] Release 附件只包含 `dist/*.zip` 及其 `.sha256`；`scripts/release.sh` 会校验 zip 内是否含 `LICENSE`、`NOTICE.md` 与 `licenses/OpenJFX-GPLv2-CE.txt`
- [ ] 若使用 `--native-titlebar` 构建，jar 内必须含 `META-INF/MODIFIED-NOTICE.txt`，且修改日期与 Release 说明一致
