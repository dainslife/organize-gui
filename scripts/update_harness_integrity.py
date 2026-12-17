#!/usr/bin/env python3
"""Regenerate organize_gui/harness_manifest.json from the external harness package.

Run after an intentional change to packages/organize-harness/organize_harness.
The app verifies this digest before using the built-in harness.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from organize_gui.harness_runtime import (  # noqa: E402
    HARNESS_MANIFEST_PATH,
    compute_harness_digest,
    load_harness_manifest,
)

PACKAGE_DIR = ROOT / "packages" / "organize-harness" / "organize_harness"


def main() -> int:
    version = "1.0.0"
    try:
        version = str(load_harness_manifest()["version"])
    except Exception:
        pass
    payload = {
        "package": "organize-harness",
        "version": version,
        "api_version": 1,
        "sha256": compute_harness_digest(PACKAGE_DIR),
    }
    HARNESS_MANIFEST_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Updated {HARNESS_MANIFEST_PATH.relative_to(ROOT)}: {payload['sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
