#!/usr/bin/env python3
"""Regenerate organize_gui/harness_manifest.json from the installed external harness.

The harness source lives in its own repository:
https://github.com/dainslife/organize-harness

Bump the pinned tag in pyproject.toml / CI first, install the new release
(`pip install "organize-harness @ git+...@vX.Y.Z"`), then run this script from
the app checkout. The app verifies this digest before using the built-in
harness.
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

try:
    import organize_harness
except ImportError as exc:  # pragma: no cover - environment setup error
    raise SystemExit(
        "organize-harness is not installed. Install the pinned external package first."
    ) from exc

PACKAGE_DIR = Path(organize_harness.__file__).resolve().parent
if PACKAGE_DIR == ROOT or ROOT in PACKAGE_DIR.parents:
    raise SystemExit(
        "organize_harness must come from the external dependency, not from this repo: "
        f"{PACKAGE_DIR}"
    )


def main() -> int:
    payload = {
        "package": "organize-harness",
        "version": str(getattr(organize_harness, "__version__", "1.0.0")),
        "api_version": int(getattr(organize_harness, "HARNESS_API_VERSION", 1)),
        "sha256": compute_harness_digest(PACKAGE_DIR),
    }
    HARNESS_MANIFEST_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Updated {HARNESS_MANIFEST_PATH.relative_to(ROOT)}: {payload['sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
