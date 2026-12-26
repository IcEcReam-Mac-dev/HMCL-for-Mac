# HMCL for Mac

**English** | [简体中文](README.zh-CN.md)

An unofficial **macOS arm64 custom build of [Hello Minecraft! Launcher](https://github.com/HMCL-dev/HMCL) 3.16.4**, built around a custom native launcher that keeps MetalFrame / LSFG `DYLD_INSERT_LIBRARIES` injection alive from launch all the way to the Minecraft game process.

> **Unofficial build**: this repository is not the official HMCL repository. Built Release packages **do** contain `HMCL.jar` (upstream 3.16.4, or a UI-patched build when `--native-titlebar` is used) and three OpenJFX 21.0.8 jars, together with their license texts. Releases do **not** contain modpacks, game assets, account data, or any frame-generation library. See [NOTICE.md](NOTICE.md) for the exact inventory, modification notice and source offer.

## Relationship with MetalFrame / LSFG (Frame Generation)

**LSFG** (Lossless Scaling Frame Generation) generates intermediate frames to raise the perceived frame rate of games. On Apple Silicon macOS, the Metal-based implementation **MetalFrame** supplies `liblsfg_metal.dylib`, which is attached to a game process at startup via `DYLD_INSERT_LIBRARIES`.

HMCL itself has nothing to do with frame generation — it is only the launcher that starts Java, which in turn starts Minecraft. That makes the **injection chain** the whole problem:

```
MetalFrame / LSFG  ──(DYLD_INSERT_LIBRARIES=liblsfg_metal.dylib)──▶  HMCL for Mac (native launcher)
                                                                       └─▶ exec java
                                                                             └─▶ Minecraft (Metal)
                                                                                   ▲ dylib loaded here
```

For frame generation to work, `DYLD_INSERT_LIBRARIES` must survive **every** `exec` hop from the app entry point to the game process. If any intermediate binary strips `DYLD_*` variables, the dylib never reaches Minecraft and LSFG has no effect — even though the variable was set before launching.

This build exists to keep that chain unbroken. It does not bundle or patch the frame-generation library, and it does not patch `HMCL.jar` for injection purposes; it only replaces the app's launch entry point with a native executable that preserves the environment. The optional `--native-titlebar` build does modify UI-only classes of `HMCL.jar` (documented in [NOTICE.md](NOTICE.md)); release packages built with it carry a modification notice inside the jar and in `META-INF/MODIFIED-NOTICE.txt`.

## Why Not the Official HMCL.app?

The official macOS HMCL 3.16.4 app launches Java through a `/bin/bash` script. `/bin/bash` is a **SIP-protected system binary**: when macOS `exec`s it, the dynamic loader strips all `DYLD_*` environment variables for security. So if you set `DYLD_INSERT_LIBRARIES` before opening the official app, bash drops it on the very first hop — neither HMCL nor the Java / Minecraft child process ever sees `liblsfg_metal.dylib`, and MetalFrame / LSFG cannot inject into the game.

`HMCL for Mac` replaces that entry point with a Mach-O binary compiled from `src/hmcl_launcher.c`:

| | Official HMCL.app | HMCL for Mac |
| --- | --- | --- |
| Launch entry | `/bin/bash` script (SIP-protected) | Self-compiled Mach-O (not a system binary, no Hardened Runtime) |
| `DYLD_INSERT_LIBRARIES` | Cleared on `exec` | Inherited intact through `exec` to Java and Minecraft |
| Frame-generation injection | Broken at the first hop | Reaches the game process |
| Verification | None | `--launcher-check` / `--env-probe` + launcher log |
| macOS native titlebar | Not available in 3.16.4 | Optional `--native-titlebar` patch |
| `HMCL.jar` / data layout | Upstream 3.16.4 | Same layout, clean skeleton without accounts or saves |

**Practical advantages**

- **Full injection chain, verifiable**: `fork()` + `execv()` passes the complete environment to Java. `--launcher-check` prints the current `DYLD_INSERT_LIBRARIES` and `LSFGM_ENV`; `--env-probe` runs `java -version` with the full environment to confirm the injected library actually loads into Java. Java detection and `/usr/libexec/java_home` probing deliberately use a minimal environment so the injection library is not loaded into helper processes.
- **Keeps HMCL usable and unaltered for injection**: `HMCL.jar`, the configuration format, and the data layout (`.hmcl`, `hmcl-user`, `.minecraft`) stay compatible, so existing HMCL settings keep working and the launcher entry can be swapped back at any time. With `--native-titlebar`, only UI classes and `root.css` are patched (see [NOTICE.md](NOTICE.md)).
- **Signed in a way that preserves injection**: ad-hoc codesigning without Hardened Runtime and without notarization — the trade-off that makes `DYLD_INSERT_LIBRARIES` work at all (hence the manual `xattr -cr` in the install steps).
- **Session-aware shutdown**: after the HMCL window closes, the launcher waits for the game process to exit before quitting (up to 12 hours), so MetalFrame does not mistake launcher exit for the end of the game session and cut off frame generation.
- **macOS-native polish (optional)**: `--native-titlebar` enables system traffic lights, full-bleed wallpaper and native window rounding. Java 21 + bundled JavaFX 21.0.8 (aarch64), single-instance lock (`flock`, bypass with `HMCL_ALLOW_MULTI=1`), log rotation to `<data>/.hmcl/logs/launcher.log` (`.1` past 1 MB), and `SIGTERM` / `SIGINT` forwarding come standard.

**Starting with frame generation**

Set the variable before launching the app's executable (Finder and `open` do not forward shell environment variables to a bundled app):

```bash
DYLD_INSERT_LIBRARIES="/path/to/liblsfg_metal.dylib" \
  "/Applications/HMCL for Mac.app/Contents/MacOS/HMCL for Mac"
```

Use the library path and any `LSFGM_ENV` value specified by your MetalFrame / LSFG installation. `LSFGM_ENV` is logged by the launcher for troubleshooting; it is not interpreted by the launcher itself.

## Repository Layout

```
.
├── Info.plist                         # Renamed bundle metadata template
├── LICENSE                            # GPLv3 full text + upstream Section 7 additional terms
├── NOTICE.md                          # Upstream and third-party credits
├── src/hmcl_launcher.c                # Custom native launcher (GPLv3)
├── assets/                            # Icons (from upstream HMCL)
├── scripts/build.sh                   # Generate a clean .app skeleton + ad-hoc sign + privacy check
├── scripts/release.sh                 # Generate Release zip and SHA256
└── scripts/patch_macos_titlebar.py    # Optional macOS native titlebar patch
```

`vendor/`, `build/`, `dist/`, `data/`, and `modpacks/` are excluded by `.gitignore` — **do not commit them**.

## Building

Requires macOS arm64 and Xcode Command Line Tools (`clang`, `codesign`, `ditto`).

**Option A: Extract upstream assets from an existing local HMCL.app (fastest)**

```bash
./scripts/build.sh --from /Applications/HMCL.app
```

This only reads `/Applications/HMCL.app`; it does not modify or delete anything inside it.

**Option B: Supply official assets yourself**

```bash
mkdir -p vendor/javafx
# Place official HMCL.jar 3.16.4 at vendor/HMCL.jar
# Place OpenJFX 21.0.8 mac-aarch64 base/graphics/controls jars in vendor/javafx/
./scripts/build.sh --vendor ./vendor
```

JavaFX filenames must match the hardcoded names in `src/hmcl_launcher.c`:

- `javafx-base-21.0.8-mac-aarch64.jar`
- `javafx-graphics-21.0.8-mac-aarch64.jar`
- `javafx-controls-21.0.8-mac-aarch64.jar`

**Create an uploadable Release package**

```bash
./scripts/release.sh --from /Applications/HMCL.app
```

Outputs `dist/HMCL-for-Mac-3.16.4-lsfg1-arm64.zip` (~18 MB) plus a `.sha256` checksum file.

## macOS Native Titlebar (Traffic Lights)

HMCL 3.16.4 hardcodes `StageStyle.UNDECORATED` in the `Decorator` constructor, so the window uses no system decorations: macOS traffic lights are absent and there is no setting to enable them.

Pass `--native-titlebar` to enable native traffic lights:

```bash
./scripts/build.sh --from /Applications/HMCL.app --native-titlebar
# Or build the corresponding Release package:
./scripts/release.sh --from /Applications/HMCL.app --native-titlebar
```

How `scripts/patch_macos_titlebar.py` works:

1. **Native traffic lights**: the main window style is hardcoded in two places — `StageStyle.UNDECORATED` in `Decorator` and `StageStyle.TRANSPARENT` in `Controllers.initialize` (the latter overrides the former). The patch appends `UNIFIED` to the constant pool and redirects both `StageStyle` field references to it (without modifying any existing Utf8 constants, avoiding collateral damage to the shared `Color.TRANSPARENT`).
2. **Full-bleed wallpaper**: `DecoratorSkin.lambda$new$6` subtracts the titlebar height from the wallpaper height; the patch replaces the titlebar-height bytecode with `dconst_0` so the wallpaper fills the entire window.
3. **Rounded corners**: `DecoratorSkin`'s constructor sets an 8px custom corner radius on the content layer; the patch changes `setArcWidth`/`setArcHeight` arguments to 0 so macOS native window rounding takes over.
4. **CSS styles** (appended to `assets/css/root.css`): fully disables HMCL's custom top-right window buttons (zero size + `visibility: hidden` + mouse passthrough to prevent accidental clicks); makes the titlebar transparent to reveal the wallpaper and overlays a semi-transparent frosted white layer on the content area as a divider; hides duplicate title text while keeping the back/refresh buttons on subpages; removes the dark border shadow.
5. **Integrity check**: compiled with `MACOS_NATIVE_TITLEBAR`, the launcher automatically appends `-Dhmcl.self_integrity_check.disable=true` to skip the integrity check on the patched jar.

To use a full system titlebar (including a system title) instead of the unified titlebar, run `python3 scripts/patch_macos_titlebar.py --input ... --output ... --style DECORATED`.

## Installation & First Run

```bash
cp -R "build/HMCL for Mac.app" /Applications/
xattr -cr "/Applications/HMCL for Mac.app"   # ad-hoc signed, not notarized: remove quarantine attribute
open "/Applications/HMCL for Mac.app"
```

On first launch, `Contents/Resources/data` is created automatically (`.hmcl`, `hmcl-user`, `.minecraft`).

## Environment Variables

| Variable | Purpose |
| --- | --- |
| `HMCL_JAVA_HOME` | Specify a JDK directory, taking priority over auto-detection |
| `HMCL_DATA_DIR` | Override the HMCL instance data directory |
| `HMCL_ALLOW_MULTI` | Set to `1` to bypass the single-instance lock |
| `DYLD_INSERT_LIBRARIES` | MetalFrame / LSFG injection library path (e.g. `liblsfg_metal.dylib`); inherited intact by Java and the game process — this is the core of the build |
| `LSFGM_ENV` | Logged by the launcher for troubleshooting frame-generation setup; not interpreted by the launcher itself |

## Known Limitations

- **macOS arm64 + Java 21 only**: bundled JavaFX 21.0.8 is `mac-aarch64` and mounted by fixed filenames.
- **Default data directory is `/Applications/HMCL for Mac.app/Contents/Resources/data`**: standard users may not have write permission to `/Applications`. Use `HMCL_DATA_DIR` to point to a writable directory (e.g. `~/Library/Application Support/HMCL for Mac/.hmcl`); note that game directory paths are resolved relative to the working directory, so keep the correct parent relationship between `.minecraft` and the data directory.
- **Signing & notarization**: to preserve `DYLD_INSERT_LIBRARIES` injection, `codesign` uses an ad-hoc signature without Hardened Runtime and cannot pass Apple notarization; users must run `xattr -cr` manually. Do not re-sign with Hardened Runtime, or the injection chain will break again.
- **Java detection**: the source checks a local Zulu path first, then falls back to `/usr/libexec/java_home`.
- **Source TODOs**: `alert_msg` does not escape quotes in osascript strings; `--env-probe` hardcodes `"java"` as `argv[0]`; the `pgrep -f gameDir` poll before exit can run up to 12 hours and may match unrelated processes; `spawn_wait` is unused and emits one `-Wunused-function` warning at compile time (harmless).

## License

Licensed under [GPLv3 + upstream Section 7 additional terms](LICENSE). Release packages built by `scripts/release.sh` include `HMCL.jar`, OpenJFX jars, `LICENSE`, `NOTICE.md` and `licenses/OpenJFX-GPLv2-CE.txt`; modified jars carry `META-INF/MODIFIED-NOTICE.txt`. When redistributing modified builds, keep adjusting the software name or version number and preserve upstream copyright notices; see [NOTICE.md](NOTICE.md) for the modification details and written source offer. The previously published `3.16.4-lsfg1` package predates this packaging and must be rebuilt before republishing.

## Pre-Release Checklist

- [ ] `git status` shows no `data/`, `modpacks/`, `vendor/`, `*.zip`, or `accounts.json`
- [ ] `git remote -v` points to your own GitHub repository before `git push`
- [ ] Release assets contain only `dist/*.zip` and its `.sha256`; `scripts/release.sh` verifies that `LICENSE`, `NOTICE.md` and `licenses/OpenJFX-GPLv2-CE.txt` are inside the zip
- [ ] If built with `--native-titlebar`, the jar contains `META-INF/MODIFIED-NOTICE.txt` and the modification date matches the release notes
