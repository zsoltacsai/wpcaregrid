#!/usr/bin/env python3
"""Keep the Vite CSS build bound to reviewed runtime sources.

Tailwind 4's automatic content detection walks every tracked file. That made
the committed build depend on prose: the literal "row-21" in a status report
produced `.row-21 { grid-row: 21 }`, so editing documentation changed the CSS
hash and broke `verify-committed-vite-build.py`. Automatic detection would also
scan local view caches, which are generated state rather than repository bytes.

The stylesheet must therefore disable automatic detection and list only the
directories that actually carry markup. Adding a new source is a deliberate
change that has to update this test.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STYLESHEET = ROOT / "resources" / "css" / "app.css"
EXPECTED_SOURCES = {
    "../../resources/views/**/*.php",
    "../../resources/js/**/*.js",
}


def main() -> int:
    text = STYLESHEET.read_text(encoding="utf-8")

    imports = re.findall(r"@import\s+['\"]tailwindcss['\"]([^;]*);", text)
    if len(imports) != 1:
        print("TAILWIND_SOURCE=STOP;CODE=tailwind_import_count")
        return 1
    options = imports[0].replace(" ", "")
    if options != "source(none)":
        print("TAILWIND_SOURCE=STOP;CODE=automatic_detection_enabled")
        return 1

    sources = set(re.findall(r"@source\s+['\"]([^'\"]+)['\"]", text))
    if sources != EXPECTED_SOURCES:
        missing = sorted(EXPECTED_SOURCES - sources)
        extra = sorted(sources - EXPECTED_SOURCES)
        print(f"TAILWIND_SOURCE=STOP;CODE=source_set_mismatch;MISSING={missing};EXTRA={extra}")
        return 1

    if re.search(r"@source\s+not\b", text):
        print("TAILWIND_SOURCE=STOP;CODE=redundant_exclusion")
        return 1

    print(f"TAILWIND_SOURCE=PASS;SOURCES={len(sources)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
