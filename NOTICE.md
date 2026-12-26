# Credits, Third-Party Licenses, and Source Availability

This project is **not** an official release of Hello Minecraft! Launcher. It is a
custom macOS arm64 build based on HMCL, intended for local launching and
frame-generation injection experiments.

## What is in a Release package

Release packages built by `scripts/release.sh` contain:

- `HMCL-LSFGMac.app` (the bundle name follows `APP_NAME`)
  - `Contents/MacOS/...` - native launcher compiled from `src/hmcl_launcher.c`
  - `Contents/Resources/HMCL.jar` - either the unmodified official HMCL 3.16.4
    jar, or a **modified** jar when built with `--native-titlebar`
  - `Contents/Resources/javafx/*.jar` - OpenJFX 21.0.8 macOS aarch64 binaries
  - `Contents/Resources/hmcl.icns`, `hmcl.png` - icons from upstream HMCL
  - `Contents/Resources/licenses/` - copies of all license and notice files
- `LICENSE` - GPLv3 plus HMCL Section 7 additional terms and this build's notes
- `NOTICE.md` - this file
- `licenses/OpenJFX-GPLv2-CE.txt` - OpenJFX GPLv2 + Classpath Exception text
- the matching `.sha256` checksum file

The release package does **not** contain modpacks, Minecraft game assets
(`assets/` under a game directory, `libraries/`, `versions/`), account
credentials, saves, or any frame-generation library (`liblsfg_metal.dylib` and
the MetalFrame/LSFG runtime are supplied by the user).

> Releases named `3.16.4-lsfg1` were published before this notice was corrected
> and did not include the root license files. Rebuild with
> `./scripts/release.sh` before republishing; do not treat `3.16.4-lsfg1` as the
> current packaging standard.

## Upstream project

- **Hello Minecraft! Launcher (HMCL)** - https://github.com/HMCL-dev/HMCL
  - License: GPLv3, plus the following additional terms under GPLv3 Section 7
    (copied verbatim from upstream `LICENSE`):
    - "When you distribute a modified version of the software, you must change
      the software name or the version number in a reasonable way in order to
      distinguish it from the original version. Under GPLv3, 7(c)."
    - "You must not remove the copyright declaration displayed in the software.
      Under GPLv3, 7(b)."
  - This repository satisfies 7(c) by using a distinct bundle display name,
    version (`3.16.4-lsfg1` or later), and bundle identifier, and satisfies 7(b)
    by preserving the copyright declarations in HMCL and in `Info.plist`.
  - Upstream `HMCL.jar` contains separate license texts for bundled components
    (for example nanohttpd, JNA, jsoup). Those files must remain in the jar.
- **OpenJFX 21.0.8 (macOS aarch64)** - `javafx-base`, `javafx-graphics`,
  `javafx-controls`
  - License: GPLv2 with Classpath Exception (official OpenJFX builds); full text
    in `licenses/OpenJFX-GPLv2-CE.txt`.
  - Source: https://github.com/openjdk/jfx (OpenJFX 21.0.8 source).
- Icons `assets/hmcl.icns` and `assets/hmcl.png` are from upstream HMCL and are
  distributed under HMCL's GPLv3 terms.

## Modified `HMCL.jar` (only when built with `--native-titlebar`)

`scripts/build.sh --native-titlebar` applies `scripts/patch_macos_titlebar.py`:

- `org/jackhuang/hmcl/ui/decorator/Decorator.class` and
  `org/jackhuang/hmcl/ui/Controllers.class`: `StageStyle` field references are
  redirected to `UNIFIED` (native traffic lights).
- `org/jackhuang/hmcl/ui/decorator/DecoratorSkin.class`: wallpaper height and
  rounded-corner bytecode are adjusted.
- `assets/css/root.css`: a macOS native title-bar CSS block is appended.
- `META-INF/MODIFIED-NOTICE.txt`: added by `scripts/stamp_modified_jar.py` with
  the build date, the changed files, and the source-offer pointer; the same
  script also injects `META-INF/licenses/HMCL-GPLv3.txt` and
  `META-INF/licenses/NOTICE.md` into the jar.
- `-Dhmcl.self_integrity_check.disable=true` is passed at launch because the
  upstream self-integrity signature no longer matches the patched jar.

The modified jar is a modified version of HMCL and remains under GPLv3 plus the
upstream Section 7 terms. It is **not** endorsed by the HMCL authors.

## Corresponding Source and written offer

For each Release package, the complete corresponding source is:

- Native launcher and build/release scripts: this repository at the release tag
  or commit shown in the Release notes (`src/`, `scripts/`, `Info.plist`).
- HMCL: upstream source at https://github.com/HMCL-dev/HMCL tag `v3.16.4`, with
  the optional modifications defined by `scripts/patch_macos_titlebar.py` and
  `scripts/stamp_modified_jar.py` in this repository (scripts used to control
  compilation and installation are included in the same repository).
- OpenJFX 21.0.8: source from https://github.com/openjdk/jfx at the matching
  21.0.8 tag / `jfx21u` branch.
- Native launcher contains no third-party code beyond HMCL-derived assets.

Written offer: for at least three (3) years from the date of a Release, the
maintainer offers, to anyone who receives that Release package, a copy of the
Corresponding Source on a medium customarily used for software interchange, for
no more than the cost of physically performing the distribution. Request it by
opening an issue at
https://github.com/IcEcReam-Mac-dev/HMCL-for-Mac/issues (state the release tag
and that you are requesting the GPL source offer).

## Original code in this repository

- `src/hmcl_launcher.c` is the custom native launcher written for this
  repository and licensed under GPLv3 (see `LICENSE`).
- `scripts/patch_macos_titlebar.py`, `scripts/build.sh`,
  `scripts/release.sh`, and `scripts/stamp_modified_jar.py` are original code
  licensed under GPLv3.
