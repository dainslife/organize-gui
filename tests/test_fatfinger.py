"""Pure tests for the fat-finger risk assessment in the external harness."""

from __future__ import annotations

import unittest
from pathlib import Path

from organize_harness import RiskAssessment, assess_rule_risk

HOME = Path("/Users/tester")


def _rule(
    *,
    actions: list | None = None,
    filters: list | None = None,
    locations: list | None = None,
    **extra: object,
) -> dict:
    return {
        "name": "rule",
        "locations": ["~/Downloads"] if locations is None else locations,
        "filters": [{"extension": "pdf"}] if filters is None else filters,
        "actions": ["trash"] if actions is None else actions,
        **extra,
    }


def _risk(rule: dict) -> RiskAssessment:
    return assess_rule_risk(rule, home=HOME)


class PermanentLossTest(unittest.TestCase):
    def test_narrowed_trash_in_downloads_is_not_catastrophic(self) -> None:
        for actions in (
            ["trash"],
            [{"move": {"dest": "~/Documents/Sorted/"}}],
            [{"copy": {"dest": "~/Backup/"}}],
            [{"rename": {"new_name": "{name}_x{extension}"}}],
        ):
            with self.subTest(actions=actions):
                risk = _risk(_rule(actions=actions))
                self.assertFalse(risk.catastrophic)
                self.assertEqual(risk.reasons, ())

    def test_read_only_actions_never_warn_even_without_filter(self) -> None:
        for actions in (["echo"], ["confirm"], [{"macos_tags": ["X"]}]):
            with self.subTest(actions=actions):
                risk = _risk(_rule(actions=actions, filters=[], locations=["/"]))
                self.assertFalse(risk.catastrophic)

    def test_delete_shell_python_write_and_filter_are_permanent_loss(self) -> None:
        cases = [
            (["delete"], [{"extension": "pdf"}], "delete"),
            ([{"shell": "rm -rf ~"}], [{"extension": "pdf"}], "shell"),
            ([{"python": "print(1)"}], [{"extension": "pdf"}], "python_action"),
            ([{"write": {"text": "x", "outfile": "~/notes.txt"}}], [{"extension": "pdf"}], "write"),
            (["trash"], [{"python": "return True"}], "python_filter"),
            (["trash"], [{"not": {"python": "return True"}}], "python_filter"),
        ]
        for actions, filters, code in cases:
            with self.subTest(code=code):
                risk = _risk(_rule(actions=actions, filters=filters))
                self.assertIn(code, risk.permanent_loss)
                self.assertTrue(risk.catastrophic)

    def test_overwrite_conflict_is_permanent_loss_for_all_conflict_actions(self) -> None:
        for name, value in (
            ("move", {"dest": "~/Documents/Sorted/", "on_conflict": "overwrite"}),
            ("copy", {"dest": "~/Backup/", "on_conflict": "overwrite"}),
            ("rename", {"new_name": "{name}_x{extension}", "on_conflict": "overwrite"}),
            ("symlink", {"dest": "~/Links/", "on_conflict": "overwrite"}),
            ("hardlink", {"dest": "~/Links/", "on_conflict": "overwrite"}),
        ):
            with self.subTest(name=name):
                risk = _risk(_rule(actions=[{name: value}]))
                self.assertIn("overwrite_conflict", risk.permanent_loss)

    def test_non_overwrite_conflict_modes_are_not_permanent_loss(self) -> None:
        for mode in ("skip", "rename_new", "rename_existing", "deduplicate", "trash"):
            with self.subTest(mode=mode):
                risk = _risk(_rule(actions=[{"move": {"dest": "~/Documents/Sorted/", "on_conflict": mode}}]))
                self.assertNotIn("overwrite_conflict", risk.permanent_loss)
                self.assertFalse(risk.catastrophic)

    def test_link_creation_gets_other_catastrophic_warning(self) -> None:
        for name in ("symlink", "hardlink"):
            risk = _risk(_rule(actions=[{name: {"dest": "~/Links/"}}]))
            self.assertIn("link_creation", risk.other_catastrophic)
            self.assertTrue(risk.catastrophic)


class ScopeGuardTest(unittest.TestCase):
    def test_unfiltered_or_match_all_file_operations_warn(self) -> None:
        for name in ("trash", "move", "copy", "rename", "symlink", "hardlink"):
            action = {name: {"dest": "~/Documents/Sorted/", "new_name": "{name}_x"}} if name != "trash" else name
            with self.subTest(name=name):
                risk = _risk(_rule(actions=[action], filters=[]))
                self.assertIn("unfiltered_operation", risk.other_catastrophic)
        for filters in (
            [{"name": {"match": "*"}}],
            [{"regex": ".*"}],
            [{"hash": "sha256"}],
            [{"not": {"extension": "pdf"}}],
            [{"size": ">= 0B"}],
            [{"lastmodified": {"days": 400, "mode": "newer"}}],
            [{"macos_tags": []}],
        ):
            with self.subTest(filters=filters):
                self.assertIn("unfiltered_operation", _risk(_rule(filters=filters)).other_catastrophic)

    def test_filter_mode_none_warns(self) -> None:
        risk = _risk(_rule(filters=[{"extension": "pdf"}], actions=["trash"], filter_mode="none"))
        self.assertIn("unfiltered_operation", risk.other_catastrophic)

    def test_dangerous_locations_warn_for_changing_actions(self) -> None:
        for location in (
            "/",
            "~",
            "~/Library",
            "~/Library/Caches",
            "~/.ssh",
            "~/.config/app",
            "/System/Library",
            "/etc",
            "/tmp/foo",
            "/Volumes",
            "/Volumes/Backup",
            "relative/path",
            "~/Downloads/../../etc",
            "~/*",
        ):
            with self.subTest(location=location):
                risk = _risk(_rule(locations=[location], filters=[{"extension": "pdf"}]))
                self.assertIn("dangerous_location", risk.other_catastrophic)
        for location in ("~/Downloads", "~/Desktop", "~/Documents/Sub", "/Volumes/Backup/Photos"):
            with self.subTest(location=location):
                self.assertFalse(_risk(_rule(locations=[location])).catastrophic)

    def test_dangerous_or_content_derived_destinations_warn(self) -> None:
        for dest in (
            "/System/Applications/",
            "/etc/",
            "~/Library/LaunchAgents/",
            "~/.ssh/",
            "/Volumes/Backup",
            "relative/path/",
            "~/Documents/{filecontent.group}/",
            "~/Documents/{regex.group}/",
            "~/Documents/{created.strftime('../../etc')}/",
            "~/Documents/{name}/../..",
        ):
            with self.subTest(dest=dest):
                risk = _risk(_rule(actions=[{"move": {"dest": dest}}], filters=[{"extension": "pdf"}]))
                self.assertIn("dangerous_destination", risk.other_catastrophic)
        for dest in ("~/Documents/Sorted/", "~/Documents/{extension}/", "~/Documents/{path.stem}/"):
            with self.subTest(dest=dest):
                self.assertFalse(
                    _risk(_rule(actions=[{"move": {"dest": dest}}], filters=[{"extension": "pdf"}])).catastrophic
                )

    def test_combined_permanent_and_other_reasons_are_both_reported(self) -> None:
        risk = _risk(
            _rule(
                actions=["delete"],
                filters=[],
                locations=["~"],
            )
        )
        self.assertEqual(risk.permanent_loss, ("delete",))
        self.assertIn("unfiltered_operation", risk.other_catastrophic)
        self.assertIn("dangerous_location", risk.other_catastrophic)


if __name__ == "__main__":
    unittest.main()
