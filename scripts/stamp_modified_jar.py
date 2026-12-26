#!/usr/bin/env python3
"""Stamp a patched HMCL.jar with a GPLv3 Section 5(a) modification notice.

Usage:
    stamp_modified_jar.py <HMCL.jar> [--date YYYY-MM-DD]

Adds/replaces META-INF/MODIFIED-NOTICE.txt in the jar. The notice lists the
files changed by scripts/patch_macos_titlebar.py, the modification date, the
upstream source, and the written-offer location.
"""

import argparse
import datetime
import os
import shutil
import sys
import zipfile

NOTICE_PATH = "META-INF/MODIFIED-NOTICE.txt"
GPL_PATH = "META-INF/licenses/HMCL-GPLv3.txt"
NOTICE_DOC_PATH = "META-INF/licenses/NOTICE.md"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

NOTICE_TEMPLATE = """\
MODIFIED BUILD NOTICE
=====================

This HMCL.jar is a modified build of Hello Minecraft! Launcher 3.16.4.
It is NOT an official HMCL release and is not endorsed by the HMCL authors.

Upstream project : Hello Minecraft! Launcher (HMCL)
Upstream source  : https://github.com/HMCL-dev/HMCL  (tag v3.16.4)
License          : GNU GPL v3, plus the upstream GPLv3 Section 7 additional
                   terms (see META-INF/licenses/HMCL-GPLv3.txt,
                   META-INF/licenses/NOTICE.md and LICENSE in the release
                   package)

Modified on      : {date}
Modified by      : scripts/patch_macos_titlebar.py (HMCL-for-Mac)
Changes          : - Decorator.class, Controllers.class: StageStyle references
                     redirected to UNIFIED (native macOS traffic lights)
                   - DecoratorSkin.class: wallpaper height and corner radius
                     bytecode adjusted
                   - assets/css/root.css: macOS native title-bar CSS appended
                   - META-INF/MODIFIED-NOTICE.txt: this notice
                   - launched with -Dhmcl.self_integrity_check.disable=true

Corresponding Source: upstream HMCL v3.16.4 plus the scripts in
https://github.com/IcEcReam-Mac-dev/HMCL-for-Mac
Written offer and license notices: see NOTICE.md and LICENSE in the release
package and the repository above.
"""


def stamp(jar_path: str, date_text: str) -> None:
    notice = NOTICE_TEMPLATE.format(date=date_text).encode("utf-8")
    added = {
        NOTICE_PATH: notice,
        GPL_PATH: open(os.path.join(ROOT, "LICENSE"), "rb").read(),
        NOTICE_DOC_PATH: open(os.path.join(ROOT, "NOTICE.md"), "rb").read(),
    }
    tmp_path = jar_path + ".tmp-stamp"
    with zipfile.ZipFile(jar_path, "r") as src, zipfile.ZipFile(
        tmp_path, "w", compression=zipfile.ZIP_DEFLATED
    ) as dst:
        for item in src.infolist():
            if item.filename in added:
                continue
            data = src.read(item.filename)
            dst.writestr(item, data)
        for name, data in added.items():
            dst.writestr(name, data)
    shutil.move(tmp_path, jar_path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("jar")
    parser.add_argument("--date", default=None)
    args = parser.parse_args()
    date_text = args.date or datetime.date.today().isoformat()
    try:
        zipfile.ZipFile(args.jar).testzip()
    except zipfile.BadZipFile:
        print(f"not a jar/zip: {args.jar}", file=sys.stderr)
        return 1
    stamp(args.jar, date_text)
    print(f"stamped {args.jar} with {NOTICE_PATH} ({date_text})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
