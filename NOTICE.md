# Credits and Third-Party Licenses

This project is **not** an official release of Hello Minecraft! Launcher. It is a custom macOS arm64 build based on HMCL, intended for local launching and frame-generation injection experiments.

## Upstream Project

- **Hello Minecraft! Launcher (HMCL)** — https://github.com/HMCL-dev/HMCL
  - License: GPLv3, with the following additional terms under GPLv3 Section 7:
    - Modified distributions must change the software name or version number in a reasonable manner to distinguish them from the original (7(c)).
    - Copyright notices displayed by the software must not be removed (7(b)).
  - This repository satisfies 7(c) via `APP_NAME=HMCL for Mac`, `APP_VERSION=3.16.4-lsfg1`, and a modified Bundle Identifier (`local.hmcl-for-mac.launcher`), and satisfies 7(b) by preserving upstream copyright notices.
  - Upstream `HMCL.jar` also contains separate license texts for bundled components such as nanohttpd; these must remain inside the original jar and must not be stripped when redistributing.

## Third-Party Components Distributed With Builds

- **OpenJFX 21.0.8 (macOS aarch64)** — `javafx-base`, `javafx-graphics`, `javafx-controls`
  - License: GPLv2 with Classpath Exception (official OpenJFX builds)
  - Source: https://openjfx.io/
- Icons `assets/hmcl.icns` and `assets/hmcl.png` are taken from upstream HMCL and copyright their respective upstream authors.

## Original Code in This Repository

- `src/hmcl_launcher.c` is the custom native launcher written for this repository and licensed under GPLv3 (see `LICENSE`).
- `scripts/patch_macos_titlebar.py` is an optional patch written for this repository: it redirects `StageStyle` field references in `Decorator.class` and `Controllers.class` to `UNIFIED` (native traffic lights), adjusts the wallpaper height and corner-radius bytecode in `DecoratorSkin`, and appends macOS titlebar styles to `root.css`. Upstream `HMCL.jar` itself is not distributed by this repository; the patch is applied locally by the user at build time.

## Content Not Distributed in This Repository

`HMCL.jar`, OpenJFX jars, modpacks, game assets (`assets/`, `libraries/`, `versions/`), account configs, and saves are **not** included here. Obtain them from their respective official sources. The build scripts support extracting these upstream assets from an existing local installation.
