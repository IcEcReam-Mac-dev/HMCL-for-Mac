致谢与第三方许可
本项目 不是 Hello Minecraft! Launcher 官方版本，而是基于其构建的 macOS arm64 定制打包，仅用于本地启动与插帧注入实验。
上游项目
- Hello Minecraft! Launcher (HMCL) — https://github.com/HMCL-dev/HMCL
  - 许可：GPLv3，并附加以下条款（依据 GPLv3 第 7 条）：
    - 分发修改版时，必须以合理方式修改软件名称或版本号，以示与原始版本不同（7(c)）；
    - 不得移除软件中显示的版权声明（7(b)）。
  - 本仓库通过 APP_NAME=HMCL-LSFGMac、APP_VERSION=3.16.4-lsfg1 与修改过的 Bundle Identifier 满足 7(c)，并保留上游版权声明满足 7(b)。
  - 上游 HMCL.jar 内还包含 nanohttpd 等组件的独立许可文本，分发时须一并保留在原 jar 中，不得剥离。
随包分发的第三方组件
- OpenJFX 21.0.8 (macOS aarch64) — javafx-base / javafx-graphics / javafx-controls
  - 许可：GPLv2 with Classpath Exception（OpenJFX 官方构建）
  - 获取：https://openjfx.io/
- 图标 assets/hmcl.icns、assets/hmcl.png 取自上游 HMCL，版权归上游作者所有。
本项目自有代码
src/hmcl_launcher.c 为本仓库自研的原生启动器，按 GPLv3 授权，详见 LICENSE。
scripts/patch_macos_titlebar.py 为本仓库自研的可选补丁：重定向 Decorator.class 与 Controllers.class 中的 StageStyle 字段引用为 UNIFIED（原生红绿灯），调整 DecoratorSkin 的壁纸高度与圆角字节码，并在 root.css 末尾追加 macOS 标题栏样式。上游 HMCL.jar 本体不由本仓库分发，补丁在用户本地构建时应用。
不随仓库分发的内容
HMCL.jar、OpenJFX jar、整合包（modpacks）、游戏资源（assets/libraries/versions）、账号配置与存档均不包含在本仓库中，请从各自官方渠道获取。构建脚本支持从你本机已有的安装提取这些上游素材。
