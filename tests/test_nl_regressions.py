"""Regression tests for the local NL parser and harness safety warnings."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from organize_gui.harness import safety_warnings, sanitize_and_validate_rule
from organize_gui.nl_parser import LLMSettings, _call_llm_provider, parse_local_nl


def _filters(prompt: str) -> list:
    with patch("organize_gui.nl_parser.validate_with_organize_cli", return_value=None):
        return parse_local_nl(prompt).rule["filters"]


class LocalParserAgeTest(unittest.TestCase):
    def test_korean_particle_after_il_keeps_age_filter(self) -> None:
        # Used to drop the age filter and trash *every* zip.
        for prompt in ("7일이 지난 zip 삭제", "7일된 zip 삭제", "7일 지난 zip 삭제"):
            with self.subTest(prompt=prompt):
                self.assertIn({"lastmodified": {"mode": "older", "days": 7}}, _filters(prompt))

    def test_calendar_date_is_not_an_age(self) -> None:
        filters = _filters("12월 7일에 받은 pdf 정리")
        self.assertFalse(any(isinstance(f, dict) and "lastmodified" in f for f in filters))

    def test_english_days_and_short_form(self) -> None:
        self.assertIn({"lastmodified": {"mode": "older", "days": 30}}, _filters("delete dmg older than 30 days"))
        self.assertIn({"lastmodified": {"mode": "older", "days": 3}}, _filters("trash 3d old zip"))


class LocalParserExtensionTest(unittest.TestCase):
    def test_english_word_download_is_not_an_extension(self) -> None:
        self.assertEqual(_filters("move pdf files from download folder to ~/Documents/PDF"), [{"extension": "pdf"}])

    def test_dotted_ambiguous_extension_still_works(self) -> None:
        self.assertEqual(_filters(".part 파일 삭제"), [{"extension": "part"}])

    def test_destination_folder_name_is_not_an_extension(self) -> None:
        self.assertEqual(_filters("move files to ~/Archive/zip"), [])


class SafetyWarningTest(unittest.TestCase):
    def test_shell_and_python_are_flagged(self) -> None:
        rule, warnings, errors = sanitize_and_validate_rule(
            {"locations": ["~/Downloads"], "filters": [{"python": "return True"}], "actions": [{"shell": "rm -rf ~"}]}
        )
        self.assertEqual(errors, [])
        joined = "\n".join(warnings)
        self.assertIn("'shell'", joined)
        self.assertIn("'python' 필터", joined)

    def test_unfiltered_trash_and_permanent_delete_are_flagged(self) -> None:
        warns = safety_warnings({"locations": ["~/Downloads"], "filters": [], "actions": ["delete"]})
        self.assertEqual(len(warns), 2)

    def test_ordinary_rule_has_no_safety_warning(self) -> None:
        rule = {"locations": ["~/Downloads"], "filters": [{"extension": "dmg"}], "actions": ["trash"]}
        self.assertEqual(safety_warnings(rule), [])


class LLMResponseShapeTest(unittest.TestCase):
    def test_blocked_gemini_reply_raises_readable_error(self) -> None:
        settings = LLMSettings(provider="gemini", api_key="k")
        blocked = {"promptFeedback": {"blockReason": "SAFETY"}}
        with patch("organize_gui.nl_parser._http_post_json", return_value=blocked):
            with self.assertRaises(RuntimeError) as ctx:
                _call_llm_provider(settings, [{"role": "user", "content": "x"}])
        self.assertIn("SAFETY", str(ctx.exception))

    def test_openai_null_content_raises_runtime_error(self) -> None:
        settings = LLMSettings(provider="openai", api_key="k")
        reply = {"choices": [{"message": {"content": None}}]}
        with patch("organize_gui.nl_parser._http_post_json", return_value=reply):
            with self.assertRaises(RuntimeError):
                _call_llm_provider(settings, [{"role": "user", "content": "x"}])

    def test_anthropic_reply_text_is_returned(self) -> None:
        settings = LLMSettings(provider="anthropic", api_key="k")
        reply = {"content": [{"type": "text", "text": "name: x"}]}
        with patch("organize_gui.nl_parser._http_post_json", return_value=reply):
            self.assertEqual(_call_llm_provider(settings, [{"role": "user", "content": "x"}]), "name: x")


if __name__ == "__main__":
    unittest.main()
