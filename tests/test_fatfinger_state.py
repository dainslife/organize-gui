"""Tests for content-addressed fat-finger approval state."""

from __future__ import annotations

import json
import stat
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from organize_gui.fatfinger import (
    approve_rule,
    is_approved,
    load_approvals,
    rule_signature,
    save_approvals,
)


class ApprovalStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.rule = {
            "name": "Delete old PDFs",
            "enabled": True,
            "locations": ["~/Downloads"],
            "filters": [{"extension": "pdf"}],
            "actions": ["delete"],
        }

    def test_signature_is_deterministic_and_content_sensitive(self) -> None:
        self.assertEqual(rule_signature(self.rule), rule_signature(dict(self.rule)))
        reordered = {k: self.rule[k] for k in reversed(list(self.rule))}
        self.assertEqual(rule_signature(self.rule), rule_signature(reordered))
        changed = dict(self.rule, name="Delete old PDFs!")
        self.assertNotEqual(rule_signature(self.rule), rule_signature(changed))
        changed_actions = dict(self.rule, actions=["delete", "echo"])
        self.assertNotEqual(rule_signature(self.rule), rule_signature(changed_actions))
        # Form-sync defaults do not change identity; a real edit does.
        synced = dict(
            self.rule,
            subfolders=False,
            targets="files",
            filter_mode="all",
        )
        self.assertEqual(rule_signature(self.rule), rule_signature(synced))
        self.assertNotEqual(
            rule_signature(self.rule), rule_signature(dict(synced, filter_mode="none"))
        )

    def test_approval_persists_with_private_permissions_and_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "approved_rules.json"
            approvals: dict = {}
            stamp = datetime(2026, 12, 17, 7, 0, tzinfo=timezone.utc)
            self.assertTrue(approve_rule(self.rule, approvals, now=stamp))
            self.assertFalse(approve_rule(self.rule, approvals))  # idempotent
            self.assertTrue(is_approved(self.rule, approvals))
            save_approvals(path, approvals)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            raw = json.loads(path.read_text(encoding="utf-8"))
            sig = rule_signature(self.rule)
            self.assertEqual(raw[sig]["name"], "Delete old PDFs")
            self.assertEqual(raw[sig]["approved_at"], "2026-12-17T07:00:00+00:00")
            loaded = load_approvals(path)
            self.assertTrue(is_approved(self.rule, loaded))
            # Enable/disable is not part of rule identity.
            self.assertTrue(is_approved(dict(self.rule, enabled=False), loaded))
            self.assertFalse(is_approved(dict(self.rule, name="Other"), loaded))

    def test_missing_or_corrupt_approval_file_fails_safe(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "approved_rules.json"
            self.assertEqual(load_approvals(path), {})
            path.write_text("{not json", encoding="utf-8")
            self.assertEqual(load_approvals(path), {})
            path.write_text('{"short": {}, "x": {"name": "y"}}', encoding="utf-8")
            self.assertEqual(load_approvals(path), {})
            self.assertFalse(is_approved(self.rule, {}))


if __name__ == "__main__":
    unittest.main()
