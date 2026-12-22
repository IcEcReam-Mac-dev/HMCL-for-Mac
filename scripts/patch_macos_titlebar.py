#!/usr/bin/env python3
"""
给 HMCL.jar 打 macOS 原生标题栏补丁。

原理：
  HMCL 的主窗口被两处代码设置样式：
    1. org.jackhuang.hmcl.ui.decorator.Decorator 构造函数：StageStyle.UNDECORATED
    2. org.jackhuang.hmcl.ui.Controllers.initialize：StageStyle.TRANSPARENT（后执行，会覆盖前者）
  本脚本在 class 常量池末尾追加新的 Utf8("UNIFIED") 与 NameAndType，
  并把这两个 javafx/stage/StageStyle 字段引用的 name_and_type_index 指向新条目。

  不修改任何现有 Utf8 常量：因为 Controllers.class 中 TRANSPARENT 同时被
  Color.TRANSPARENT 和 StageStyle.TRANSPARENT 共用，直接改字符串会导致
  NoSuchFieldError。重定向 Fieldref 可以只影响目标字段，不动字节码指令。

  StageStyle.UNIFIED 在 macOS 上提供系统原生红绿灯，并让应用内容区
  延伸到标题栏区域，配合 root.css 中追加的 macOS 样式隐藏 HMCL 自绘
  的窗口按钮，即可在不重写 HMCL 界面代码的情况下获得原生红绿灯。

用法：
  python3 scripts/patch_macos_titlebar.py --input ./vendor/HMCL.jar --output ./build/HMCL.jar
  python3 scripts/patch_macos_titlebar.py --input ... --output ... --style DECORATED --no-css
"""

import argparse
import struct
import sys
import zipfile

DECORATOR_CLASS = "org/jackhuang/hmcl/ui/decorator/Decorator.class"
CONTROLLERS_CLASS = "org/jackhuang/hmcl/ui/Controllers.class"
ROOT_CSS = "assets/css/root.css"
STAGE_STYLE = "javafx/stage/StageStyle"
STAGE_STYLE_DESC = "Ljavafx/stage/StageStyle;"
DECORATOR_SKIN_CLASS = "org/jackhuang/hmcl/ui/decorator/DecoratorSkin.class"

# (class 路径, 原 StageStyle 常量名)
STYLE_TARGETS = [
    (DECORATOR_CLASS, "UNDECORATED"),
    (CONTROLLERS_CLASS, "TRANSPARENT"),
]

MACOS_CSS = """

/* ===== HMCL-LSFGMac: macOS native title bar integration ===== */
/* 右上角 HMCL 自绘的窗口按钮（帮助/最小化/关闭）彻底禁用：
   尺寸归零 + visibility hidden + 鼠标穿透，避免不可见时误触。
   窗口控制改由系统原生红绿灯承担。 */
.jfx-decorator-button {
    -fx-visibility: hidden !important;
    -fx-min-width: 0 !important;
    -fx-max-width: 0 !important;
    -fx-pref-width: 0 !important;
    -fx-min-height: 0 !important;
    -fx-max-height: 0 !important;
    -fx-pref-height: 0 !important;
    -fx-opacity: 0 !important;
    -fx-mouse-transparent: true !important;
}
/* 子页面导航用的返回/刷新按钮（位于 .navigation-bar 内）保持原样可用 */
.navigation-bar .jfx-decorator-button {
    -fx-visibility: visible !important;
    -fx-min-width: 40px !important;
    -fx-max-width: 40px !important;
    -fx-pref-width: 40px !important;
    -fx-min-height: 40px !important;
    -fx-max-height: 40px !important;
    -fx-pref-height: 40px !important;
    -fx-opacity: 1 !important;
    -fx-mouse-transparent: false !important;
}
/* 顶部标题栏透明，露出壁纸（与二级菜单顶部一致） */
.jfx-tool-bar, .jfx-tool-bar.background, .title-container {
    -fx-background-color: transparent !important;
}
/* 下方内容区覆盖半透明磨砂白雾，和顶部壁纸形成清晰分隔 */
.jfx-decorator-content-container {
    -fx-background-color: -monet-surface-transparent-50 !important;
}
/* 隐藏标题栏上的图标与重复标题文字（返回箭头在 .navigation-bar 内，不受影响） */
.jfx-tool-bar .svg, .jfx-tool-bar .icon, .jfx-decorator-title {
    -fx-opacity: 0 !important;
}
.navigation-bar .svg, .navigation-bar .icon {
    -fx-opacity: 1 !important;
}
/* UNIFIED 模式下窗口底色为黑色：
   1) 去掉 HMCL 为自绘阴影预留的 8px 边距
   2) 关闭 .body 上的黑色 DropShadow（它在黑底上表现为一圈黑边） */
.window {
    -fx-padding: 0 !important;
}
.body {
    -fx-effect: null !important;
}
/* 系统标题栏已显示标题，隐藏 HMCL 自绘标题栏里的重复标题文字 */
.jfx-decorator-title {
    -fx-opacity: 0 !important;
}
/* ===== end macOS native title bar integration ===== */
"""


def parse_pool(data: bytes):
    """返回 (constant_pool_count, entries, cp_end)。entries[i] = (pos, length, tag, parsed)"""
    if data[:4] != b"\xca\xfe\xba\xbe":
        raise ValueError("不是有效的 class 文件")
    cp_end = 8
    count = struct.unpack_from(">H", data, cp_end)[0]
    cp_end += 2
    entries = {}
    i = 1
    while i < count:
        pos = cp_end
        tag = data[cp_end]
        cp_end += 1
        if tag == 1:  # CONSTANT_Utf8
            length = struct.unpack_from(">H", data, cp_end)[0]
            cp_end += 2
            value = data[cp_end:cp_end + length].decode("utf-8")
            cp_end += length
            entries[i] = (pos, cp_end - pos, tag, value)
        elif tag in (7, 8, 16, 19, 20):
            v = struct.unpack_from(">H", data, cp_end)[0]
            cp_end += 2
            entries[i] = (pos, cp_end - pos, tag, v)
        elif tag in (3, 4, 9, 10, 11, 12, 17, 18):
            v = struct.unpack_from(">HH", data, cp_end)
            cp_end += 4
            entries[i] = (pos, cp_end - pos, tag, v)
        elif tag in (5, 6):
            cp_end += 8
            entries[i] = (pos, cp_end - pos, tag, None)
            i += 1
        elif tag == 15:
            cp_end += 3
            entries[i] = (pos, cp_end - pos, tag, None)
        else:
            raise ValueError(f"未知常量池标签 {tag}（索引 {i}）")
        i += 1
    return count, entries, cp_end


def utf8_of(entries, idx):
    e = entries.get(idx)
    return e[3] if e and e[2] == 1 else None


def patch_class(data: bytes, old_style: str, new_style: str) -> bytes:
    """只重定向 StageStyle.<old_style> 字段引用到 StageStyle.<new_style>。"""
    count, entries, cp_end = parse_pool(data)

    matches = []
    for idx, (pos, length, tag, val) in entries.items():
        if tag != 9:  # CONSTANT_Fieldref
            continue
        class_idx, nat_idx = val
        if utf8_of(entries, entries[class_idx][3]) != STAGE_STYLE:
            continue
        nat = entries[nat_idx][3]
        name = utf8_of(entries, nat[0])
        desc = utf8_of(entries, nat[1])
        if name == old_style and desc == STAGE_STYLE_DESC:
            matches.append((idx, pos, nat_idx))

    if len(matches) != 1:
        raise ValueError(f"期望恰好 1 个 {STAGE_STYLE}.{old_style} 字段引用，实际 {len(matches)} 个")

    _, ref_pos, _ = matches[0]
    name_and_type_pos_in_cp = ref_pos - 10 + 3  # 相对常量池区（不含 2 字节 count）的偏移

    # 在常量池末尾追加 Utf8(new_style) 与 NameAndType(new_utf8, STAGE_STYLE_DESC)
    new_utf8 = struct.pack(">BH", 1, len(new_style.encode("utf-8"))) + new_style.encode("utf-8")
    new_utf8_idx = count
    new_nat_idx = count + 1
    desc_idx = next(i for i, e in entries.items() if e[2] == 1 and e[3] == STAGE_STYLE_DESC)
    new_nat = struct.pack(">BHH", 12, new_utf8_idx, desc_idx)

    cp_bytes = bytearray(data[10:cp_end])
    struct.pack_into(">H", cp_bytes, name_and_type_pos_in_cp, new_nat_idx)
    cp_bytes.extend(new_utf8)
    cp_bytes.extend(new_nat)

    return data[:8] + struct.pack(">H", count + 2) + bytes(cp_bytes) + data[cp_end:]


def patch_force_transparent_titlebar(data: bytes) -> bytes:
    """把 DecoratorSkin.lambda$new$2() 里的 ifeq 改成 goto，强制标题栏背景为 null（透明）。

    原字节码：invokestatic windowTransparentProperty / invokevirtual get / ifeq 13 /
              aconst_null / goto 49 / new Background ...
    把 ifeq 改成 pop; nop; nop（同样 3 字节）：丢弃 get() 的返回值后顺序落到
    aconst_null，标题栏不再画不透明背景。不引入新分支，栈状态与原 StackMapTable
    一致，避免 VerifyError。
    """
    count, entries, cp_end = parse_pool(data)
    pos = cp_end + 2 + 2 + 2  # access_flags, this_class, super_class
    iface_count = struct.unpack_from(">H", data, pos)[0]
    pos += 2 + 2 * iface_count

    field_count = struct.unpack_from(">H", data, pos)[0]
    pos += 2
    for _ in range(field_count):
        pos += 6
        attr_count = struct.unpack_from(">H", data, pos)[0]
        pos += 2
        for _ in range(attr_count):
            length = struct.unpack_from(">I", data, pos + 2)[0]
            pos += 6 + length

    method_count = struct.unpack_from(">H", data, pos)[0]
    pos += 2
    for _ in range(method_count):
        method_start = pos
        name_index = struct.unpack_from(">H", data, method_start + 2)[0]
        pos += 6
        attr_count = struct.unpack_from(">H", data, pos)[0]
        pos += 2
        for _ in range(attr_count):
            attr_name = utf8_of(entries, struct.unpack_from(">H", data, pos)[0])
            length = struct.unpack_from(">I", data, pos + 2)[0]
            attr_start = pos + 6
            if attr_name == "Code" and utf8_of(entries, name_index) == "lambda$new$2":
                code_length = struct.unpack_from(">I", data, attr_start + 4)[0]
                code_start = attr_start + 8
                code = data[code_start:code_start + code_length]
                if code[6:9] != bytes.fromhex("990007"):
                    raise ValueError("lambda$new$2 字节码不符合预期，拒绝补丁")
                # pop(0x57) + nop + nop：消费 boolean，落到 offset 9 的 aconst_null
                new_code = code[:6] + bytes.fromhex("570000") + code[9:]
                return data[:code_start] + new_code + data[code_start + code_length:]
            pos = attr_start + length
    raise ValueError("未找到 DecoratorSkin.lambda$new$2 的 Code 属性")


def patch_wallpaper_full_height(data: bytes) -> bytes:
    """改 DecoratorSkin.lambda$new$6：壁纸高度不再减去标题栏高度，铺满整个窗口。

    原字节码片段：aload_0 / getfield titleContainer / invokevirtual getHeight / dsub
    即 max(0, parent.height - titleContainer.height)。
    把取 titleContainer 高度的 3 条指令（7 字节）替换为 dconst_0 + nop*6，
    使减法变为减 0，壁纸高度 = parent.height。栈结构与 StackMapTable 不变。
    """
    import re
    count, entries, cp_end = parse_pool(data)
    pos = cp_end + 2 + 2 + 2
    iface_count = struct.unpack_from(">H", data, pos)[0]
    pos += 2 + 2 * iface_count

    field_count = struct.unpack_from(">H", data, pos)[0]
    pos += 2
    for _ in range(field_count):
        pos += 6
        attr_count = struct.unpack_from(">H", data, pos)[0]
        pos += 2
        for _ in range(attr_count):
            length = struct.unpack_from(">I", data, pos + 2)[0]
            pos += 6 + length

    method_count = struct.unpack_from(">H", data, pos)[0]
    pos += 2
    for _ in range(method_count):
        method_start = pos
        name_index = struct.unpack_from(">H", data, method_start + 2)[0]
        pos += 6
        attr_count = struct.unpack_from(">H", data, pos)[0]
        pos += 2
        for _ in range(attr_count):
            attr_name = utf8_of(entries, struct.unpack_from(">H", data, pos)[0])
            length = struct.unpack_from(">I", data, pos + 2)[0]
            attr_start = pos + 6
            if attr_name == "Code" and utf8_of(entries, name_index) == "lambda$new$6":
                code_length = struct.unpack_from(">I", data, attr_start + 4)[0]
                code_start = attr_start + 8
                code = data[code_start:code_start + code_length]
                # aload_0(0x2a) getfield(0xb4 xx xx) invokevirtual(0xb6 xx xx) dsub(0x67)
                pattern = re.compile(rb"\x2a\xb4..\xb6..\x67")
                matches = list(pattern.finditer(code))
                if len(matches) != 1:
                    raise ValueError(f"lambda$new$6 壁纸高度字节码匹配 {len(matches)} 处，拒绝补丁")
                m = matches[0]
                # dconst_0(0x0e) + nop*6，保留末尾的 dsub(0x67)
                new_code = code[:m.start()] + bytes.fromhex("0e000000000000") + code[m.start() + 7:]
                return data[:code_start] + new_code + data[code_start + code_length:]
            pos = attr_start + length
    raise ValueError("未找到 DecoratorSkin.lambda$new$6 的 Code 属性")


def patch_window_clip_radius(data: bytes) -> bytes:
    """去掉 DecoratorSkin 构造函数里 parent 的 8px 圆角裁剪，让 macOS 原生窗口圆角接管。

    setArcWidth/setArcHeight 前各有一条 ldc2_w #<double 8.0>（3 字节）。
    把它们替换为 dconst_0(0x0e)+nop+nop，使裁剪矩形圆角为 0（直角），
    超出的角由 macOS 原生窗口圆角裁掉，与标题栏完全一致。
    """
    import re
    count, entries, cp_end = parse_pool(data)

    def method_name_of(ref_idx):
        entry = entries.get(ref_idx)
        if not entry or entry[2] != 10:  # Methodref
            return None
        nat = entries[entry[3][1]][3]
        return utf8_of(entries, nat[0])

    pos = cp_end + 2 + 2 + 2
    iface_count = struct.unpack_from(">H", data, pos)[0]
    pos += 2 + 2 * iface_count
    field_count = struct.unpack_from(">H", data, pos)[0]
    pos += 2
    for _ in range(field_count):
        pos += 6
        ac = struct.unpack_from(">H", data, pos)[0]
        pos += 2
        for _ in range(ac):
            length = struct.unpack_from(">I", data, pos + 2)[0]
            pos += 6 + length
    method_count = struct.unpack_from(">H", data, pos)[0]
    pos += 2
    for _ in range(method_count):
        mstart = pos
        name_index = struct.unpack_from(">H", data, mstart + 2)[0]
        pos += 6
        ac = struct.unpack_from(">H", data, pos)[0]
        pos += 2
        for _ in range(ac):
            attr_name = utf8_of(entries, struct.unpack_from(">H", data, pos)[0])
            length = struct.unpack_from(">I", data, pos + 2)[0]
            astart = pos + 6
            if attr_name == "Code" and utf8_of(entries, name_index) == "<init>":
                code_length = struct.unpack_from(">I", data, astart + 4)[0]
                cstart = astart + 8
                code = data[cstart:cstart + code_length]
                # wide-aload(0x19 <var>) ; ldc2_w <double 8.0> ; invokevirtual <methodref>
                hits = 0
                newcode = bytearray(code)
                for m in list(re.finditer(rb"\x19.\x14..\xb6..", code, re.DOTALL)):
                    ref = struct.unpack_from(">H", code, m.start() + 6)[0]
                    if method_name_of(ref) in ("setArcWidth", "setArcHeight"):
                        ldc_pos = m.start() + 2
                        newcode[ldc_pos:ldc_pos + 3] = bytes.fromhex("0e0000")
                        hits += 1
                if hits != 2:
                    raise ValueError(f"圆角裁剪字节码匹配 {hits} 处，拒绝补丁")
                return data[:cstart] + bytes(newcode) + data[cstart + code_length:]
            pos = astart + length
    raise ValueError("未找到 DecoratorSkin 构造函数的 Code 属性")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="原始 HMCL.jar")
    ap.add_argument("--output", required=True, help="补丁后的 HMCL.jar")
    ap.add_argument("--style", default="UNIFIED", choices=["UNIFIED", "DECORATED"],
                    help="目标 StageStyle（默认 UNIFIED）")
    ap.add_argument("--no-css", action="store_true", help="不追加 macOS CSS 样式")
    args = ap.parse_args()

    with zipfile.ZipFile(args.input, "r") as zin:
        names = zin.namelist()
        patched = {}
        for cls, old in STYLE_TARGETS:
            if cls not in names:
                sys.exit(f"错误：{args.input} 中找不到 {cls}")
            patched[cls] = patch_class(zin.read(cls), old, args.style)
        if DECORATOR_SKIN_CLASS not in names:
            sys.exit(f"错误：{args.input} 中找不到 {DECORATOR_SKIN_CLASS}")
        skin_data = zin.read(DECORATOR_SKIN_CLASS)
        skin_data = patch_wallpaper_full_height(skin_data)
        skin_data = patch_window_clip_radius(skin_data)
        patched[DECORATOR_SKIN_CLASS] = skin_data
        css = zin.read(ROOT_CSS) if ROOT_CSS in names else None
        if css is not None and not args.no_css and b"HMCL-LSFGMac: macOS native title bar" not in css:
            css = css + MACOS_CSS.encode("utf-8")

        with zipfile.ZipFile(args.output, "w") as zout:
            for info in zin.infolist():
                raw = zin.read(info.filename)
                if info.filename in patched:
                    raw = patched[info.filename]
                elif info.filename == ROOT_CSS and css is not None:
                    raw = css
                # 保留原压缩方式与条目元数据
                new_info = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                new_info.compress_type = info.compress_type
                new_info.external_attr = info.external_attr
                new_info.internal_attr = info.internal_attr
                new_info.create_system = info.create_system
                zout.writestr(new_info, raw)

    print(f"已生成 {args.output}（StageStyle.{args.style}，CSS={'跳过' if args.no_css else '已追加'}）")


if __name__ == "__main__":
    main()
