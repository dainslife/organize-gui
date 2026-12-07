"""Unit tests for the organize v3 syntax harness and local natural-language parser."""

from __future__ import annotations

import unittest

from otui.harness import sanitize_and_validate_rule
from otui.nl_parser import parse_local_nl


class TestSyntaxHarness(unittest.TestCase):
    def test_auto_migrates_deprecated_keys_and_parameterless_items(self) -> None:
        raw_yaml = """```yaml
name: Legacy Rule
folders: ~/Downloads
filters:
  - filename:
      startswith: Screenshot
  - filesize: "> 10MB"
  - duplicate: true
actions:
  - trash: true
```"""
        rule, warnings, errors = sanitize_and_validate_rule(raw_yaml)
        self.assertEqual(errors, [])
        self.assertEqual(rule["locations"], ["~/Downloads"])
        self.assertIn({"name": {"startswith": "Screenshot"}}, rule["filters"])
        self.assertIn({"size": "> 10MB"}, rule["filters"])
        self.assertIn("duplicate", rule["filters"])
        self.assertEqual(rule["actions"], ["trash"])
        self.assertGreaterEqual(len(warnings), 4)

    def test_rejects_hallucinated_filter_and_action(self) -> None:
        bad = {
            "name": "Bad Rule",
            "locations": ["~/Downloads"],
            "filters": [{"magic_ai_filter": "foo"}],
            "actions": [{"teleport": "/tmp"}],
        }
        _rule, _warnings, errors = sanitize_and_validate_rule(bad)
        self.assertTrue(any("magic_ai_filter" in e for e in errors))
        self.assertTrue(any("teleport" in e for e in errors))


class TestLocalNLParser(unittest.TestCase):
    def test_parse_dmg_7_days_korean(self) -> None:
        res = parse_local_nl("다운로드에서 7일 지난 dmg 제거")
        self.assertEqual(res.source, "local")
        self.assertEqual(res.rule["locations"], ["~/Downloads"])
        self.assertIn({"extension": "dmg"}, res.rule["filters"])
        self.assertIn({"lastmodified": {"days": 7, "mode": "older"}}, res.rule["filters"])
        self.assertEqual(res.rule["actions"], ["trash"])

    def test_parse_empty_folder_adds_empty_filter(self) -> None:
        """'빈 폴더' prompts must yield the `empty` filter, not an unfiltered dirs rule.

        Regression: without `empty`, a `targets: dirs` rule matches EVERY folder
        (verified via `organize sim`), so `trash` would wipe non-empty folders too.
        """
        res = parse_local_nl("바탕화면의 빈 폴더들 제거")
        self.assertEqual(res.rule["targets"], "dirs")
        self.assertIn("empty", res.rule["filters"])
        self.assertEqual(res.rule["actions"], ["trash"])

    def test_parse_english_move_to_dest(self) -> None:
        """English 'to <path>' must become the move destination, never a source.

        Regression: the destination used to leak into `locations` while files
        were moved to a default folder (source/destination inversion).
        """
        res = parse_local_nl("move all png files from downloads to ~/Desktop/Sorted")
        self.assertEqual(res.rule["locations"], ["~/Downloads"])
        self.assertEqual(
            res.rule["actions"],
            [{"move": {"dest": "~/Desktop/Sorted/", "on_conflict": "rename_new"}}],
        )

    def test_slash_phrase_not_treated_as_path(self) -> None:
        """Phrases like '24/7' must not become a source location ('/7')."""
        res = parse_local_nl("24/7 자동으로 정리해줘")
        self.assertEqual(res.rule["locations"], ["~/Downloads"])

    def test_parse_screenshot_move_and_size(self) -> None:
        res = parse_local_nl("바탕화면의 5MB 이상 png 스크린샷을 ~/Desktop/Screenshots로 이동")
        self.assertEqual(res.rule["locations"], ["~/Desktop"])
        self.assertIn({"extension": "png"}, res.rule["filters"])
        self.assertIn({"size": ">= 5MB"}, res.rule["filters"])
        self.assertIn({"name": {"contains": "Screenshot"}}, res.rule["filters"])
        self.assertEqual(
            res.rule["actions"],
            [{"move": {"dest": "~/Desktop/Screenshots/", "on_conflict": "rename_new"}}],
        )


if __name__ == "__main__":
    unittest.main()
