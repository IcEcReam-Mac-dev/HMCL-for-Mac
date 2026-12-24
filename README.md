# HMCL for Mac

An unofficial **macOS arm64 custom build of [Hello Minecraft! Launcher](https://github.com/HMCL-dev/HMCL) 3.16.4**, bundled with a custom native launcher that lets MetalFrame / LSFG `DYLD_INSERT_LIBRARIES` injection pass through to HMCL and the game processes it spawns.

> **Unofficial build**: this repository is not the official HMCL repository and does not distribute upstream `HMCL.jar`, JavaFX, modpacks, game assets, or any account data. See [License & Credits](NOTICE.md).

## Why a Native Launcher Is Needed

The original launch script used `/bin/bash`. Because `/bin/bash` is a SIP-protected system binary, macOS clears all `DYLD_*` environment variables on `exec`, so MetalFrame's `liblsfg_metal.dylib` injection never reaches HMCL or the game process.

The Mach-O executable compiled from `src/hmcl_launcher.c` is neither a protected system binary nor built with Hardened Runtime, so `exec` preserves `DYLD_INSERT_LIBRARIES` intact and the injection chain reaches the game.

### Launcher Features

- Prefers Java 21 (matching the bundled JavaFX 21.0.8), falling back to `/usr/libexec/java_home` detection.
- On Java 21 + arm64, mounts the bundled JavaFX via `--module-path` and skips HMCL's self-patching.
- Single-instance lock (`flock`; bypass with `HMCL_ALLOW_MULTI=1`).
- Writes logs to `<data>/.hmcl/logs/launcher.log`, rotating to `.1` past 1 MB.
- Forwards `SIGTERM` / `SIGINT` to child processes; after the HMCL window closes, waits for the game process to exit before quitting so frame-generation sessions are not cut short.
- Diagnostics: `--launcher-check` (prints environment), `--env-probe` (verifies injection reaches `java`).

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
| `DYLD_INSERT_LIBRARIES` | Injection library path, passed through untouched by the launcher to Java and the game process |
| `LSFGM_ENV` | Logged to the launcher log only, for troubleshooting frame-generation setup |

## Known Limitations

- **macOS arm64 + Java 21 only**: bundled JavaFX 21.0.8 is `mac-aarch64` and mounted by fixed filenames.
- **Default data directory is `/Applications/HMCL for Mac.app/Contents/Resources/data`**: standard users may not have write permission to `/Applications`. Use `HMCL_DATA_DIR` to point to a writable directory (e.g. `~/Library/Application Support/HMCL for Mac/.hmcl`); note that game directory paths are resolved relative to the working directory, so keep the correct parent relationship between `.minecraft` and the data directory.
- **Signing & notarization**: to preserve DYLD injection, `codesign` uses an ad-hoc signature without Hardened Runtime and cannot pass Apple notarization; users must run `xattr -cr` manually.
- **Java detection**: the source checks a local Zulu path first, then falls back to `/usr/libexec/java_home`.
- **Source TODOs**: `alert_msg` does not escape quotes in osascript strings; `--env-probe` hardcodes `"java"` as `argv[0]`; the `pgrep -f gameDir` poll before exit can run up to 12 hours and may match unrelated processes; `spawn_wait` is unused and emits one `-Wunused-function` warning at compile time (harmless).

## License

Licensed under [GPLv3 + upstream Section 7 additional terms](LICENSE). When redistributing modified builds, keep adjusting the software name or version number and preserve upstream copyright notices; see [NOTICE.md](NOTICE.md).

## Pre-Release Checklist

- [ ] `git status` shows no `data/`, `modpacks/`, `vendor/`, `*.zip`, or `accounts.json`
- [ ] `git remote -v` points to your own GitHub repository before `git push`
- [ ] Release assets contain only `dist/*.zip` and its `.sha256`, along with upstream HMCL and OpenJFX license notices
