"""Fat-finger guard approvals: content-addressed "approved" state for rules.

A rule becomes approved only after the user confirms the 3-step warning for an
actual execution. Approval is stored outside config.yaml so `organize` never
sees an unknown key. It is keyed by a SHA-256 digest of the whole rule content:
editing the rule (even its name) invalidates the approval and restores the
guard. The visible "[허가 됨]" / "[Approved]" tag in the rule list is derived
from this file.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from organize_gui.fsutil import atomic_write_text

APPROVALS_FILENAME = "approved_rules.json"


def rule_signature(rule: dict[str, Any]) -> str:
    # The editor form always materializes these defaults when it syncs a rule
    # back to state. Normalize them here so approval survives a no-op sync
    # (raw rule -> form -> approved rule) while any real edit still changes
    # the hash.
    normalized = dict(rule)
    # Enable/disable only changes whether the rule runs, not what it does;
    # toggling it must not revoke or restore approval.
    normalized["enabled"] = True
    normalized.setdefault("subfolders", False)
    normalized.setdefault("targets", "files")
    normalized.setdefault("filter_mode", "all")
    if not normalized.get("tags"):
        normalized.pop("tags", None)
    canonical = yaml.safe_dump(
        normalized, sort_keys=True, allow_unicode=True, default_flow_style=False
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def load_approvals(path: Path) -> dict[str, dict[str, Any]]:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(raw, dict):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for signature, meta in raw.items():
        if isinstance(signature, str) and len(signature) == 64 and isinstance(meta, dict):
            out[signature] = meta
    return out


def save_approvals(path: Path, approvals: dict[str, dict[str, Any]]) -> None:
    atomic_write_text(
        Path(path),
        json.dumps(approvals, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        mode=0o600,
    )


def is_approved(rule: dict[str, Any], approvals: dict[str, dict[str, Any]]) -> bool:
    try:
        return rule_signature(rule) in approvals
    except Exception:
        return False


def approve_rule(
    rule: dict[str, Any],
    approvals: dict[str, dict[str, Any]],
    *,
    now: datetime | None = None,
) -> bool:
    """Mark an exact rule content as approved; returns True if newly added."""
    signature = rule_signature(rule)
    if signature in approvals:
        return False
    stamp = (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")
    approvals[signature] = {
        "name": str(rule.get("name") or "Rule"),
        "approved_at": stamp,
    }
    return True
