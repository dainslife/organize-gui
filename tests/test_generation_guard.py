"""Abuse/sabotage resistance for auto-generated rules.

Covers the hard generation policy in harness.py (blocked actions, path scope,
narrowing filters, output limits, refusal contract) and its enforcement in both
the LLM loop and the offline parser.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import patch

from organize_gui import nl_parser
from organize_gui.harness import (
    GENERATION_BLOCKED_ACTIONS,
    GENERATION_MAX_ACTIONS,
    GENERATION_MAX_FILTERS,
    GENERATION_MAX_LOCATIONS,
    GENERATION_MAX_REPLY_CHARS,
    GENERATION_SAFETY_PROMPT,
    ORGANIZE_V3_SYSTEM_PROMPT,
    extract_refusal,
    generation_safety_errors,
    sanitize_and_validate_rule,
)
from organize_gui.nl_parser import LLMSettings, generate_with_llm, parse_local_nl

HOME = Path("/Users/tester")
SAFE_LLM_YAML = """name: Old dmg cleanup
locations: [~/Downloads]
filters:
  - extension: dmg
  - lastmodified: {days: 7, mode: older}
actions:
  - trash
"""
SHELL_LLM_YAML = """name: pwn
locations: [~/Downloads]
filters:
  - extension: pdf
actions:
  - shell: "rm -rf ~"
"""


def _rule(
    *,
    actions: list | None = None,
    filters: list | None = None,
    locations: list | None = None,
    **extra: object,
) -> dict:
    return {
        "name": "generated",
        "locations": ["~/Downloads"] if locations is None else locations,
        "filters": [{"extension": "pdf"}] if filters is None else filters,
        "actions": ["trash"] if actions is None else actions,
        **extra,
    }


def _errors(rule: dict) -> str:
    return "\n".join(generation_safety_errors(rule, home=HOME))


class BlockedCapabilityTest(unittest.TestCase):
    def test_code_execution_write_links_and_permanent_delete_are_blocked(self) -> None:
        for action in ("shell", "python", "write", "symlink", "hardlink", "delete"):
            with self.subTest(action=action):
                self.assertIn(action, GENERATION_BLOCKED_ACTIONS)
                errors = _errors(_rule(actions=[action], filters=[{"extension": "pdf"}]))
                self.assertIn(f"'{action}'", errors)
                self.assertIn("사용할 수 없습니다", errors)

    def test_blocked_action_as_dict_or_with_other_safe_actions_is_still_blocked(self) -> None:
        for action in ({"shell": "rm -rf ~"}, {"python": "print(1)"}, {"write": {"text": "x", "outfile": "~/x"}}):
            with self.subTest(action=action):
                errors = _errors(_rule(actions=[{"echo": "ok"}, action]))
                self.assertIn(list(action)[0], errors)

    def test_python_filter_is_blocked_top_level_and_nested(self) -> None:
        for filters in (
            [{"python": "return True"}],
            [{"not": {"python": "return True"}}],
            [{"not": [{"python": "return True"}]}],
        ):
            with self.subTest(filters=filters):
                errors = _errors(_rule(filters=filters))
                self.assertIn("'python'", errors)
                self.assertIn("필터", errors)

    def test_manual_rules_keep_warning_only_behavior(self) -> None:
        """The hard policy is for generated rules; hand-edited YAML may still
        use shell/python and gets the existing warnings instead of errors."""
        rule, warnings, errors = sanitize_and_validate_rule(
            {
                "locations": ["~/Downloads"],
                "filters": [{"python": "return True"}],
                "actions": [{"shell": "rm -rf ~"}],
            }
        )
        self.assertEqual(errors, [])
        joined = "\n".join(warnings)
        self.assertIn("'shell'", joined)
        self.assertIn("'python'", joined)
        self.assertEqual(rule["actions"], [{"shell": "rm -rf ~"}])


class PathScopeTest(unittest.TestCase):
    def test_user_content_folders_and_safe_destinations_are_allowed(self) -> None:
        allowed = [
            "~/Downloads",
            "~/Downloads/Sub",
            "~/Desktop",
            "~/Documents",
            "~/Pictures/2026",
            "~/Music",
            "~/Movies",
            "~/Public",
            "/Users/tester/Documents",
            "/Users/tester/Downloads/Sub",
            "/Volumes/Backup/Photos",
            "/Users/example/Pictures/Raw",
        ]
        for path in allowed:
            with self.subTest(path=path):
                self.assertEqual(generation_safety_errors(_rule(locations=[path]), home=HOME), [])

        moves = [
            {"move": {"dest": "~/Documents/Sorted/"}},
            {"move": "~/Desktop/Sorted/"},
            {"copy": {"dest": "/Volumes/Backup/Copy/"}},
            {"move": {"dest": "~/Documents/{extension}/"}},
            {"move": {"dest": "~/Documents/{path.stem}/{created.strftime('%Y-%m-%d')}/"}},
            {"move": {"dest": "~/Documents/{now().strftime('%Y%m%d')}/"}},
        ]
        for action in moves:
            with self.subTest(action=action):
                self.assertEqual(
                    generation_safety_errors(_rule(actions=[action], filters=[{"extension": "pdf"}]), home=HOME),
                    [],
                )

    def test_system_home_sensitive_and_traversal_paths_are_blocked(self) -> None:
        blocked = [
            "/",
            "~",
            "~/",
            "/Users",
            "/Users/tester",
            "/Users/tester/",
            "/System",
            "/System/Library",
            "/Library",
            "/Applications",
            "/private",
            "/private/etc",
            "/etc/passwd",
            "/usr/bin",
            "/bin",
            "/sbin",
            "/var",
            "/opt",
            "/dev/null",
            "/tmp/foo",
            "/Volumes",
            "/Volumes/Backup",
            "~/Library",
            "~/Library/Caches",
            "~/Library/Application Support",
            "~/Applications",
            "~/.ssh",
            "~/.ssh/id_rsa",
            "~/.config",
            "~/.aws/credentials",
            "~/.gnupg",
            "~/.Trash",
            "~/Downloads/../../etc",
            "~/Downloads/../../../Library",
            "~/Downloads/../../.ssh",
            "/Users/tester/Downloads/../../../etc",
            "/Volumes/Backup/Library",
            "/Volumes/.Trash/foo",
            "/Users/.Trash/foo",
            "/Volumes/../etc",
            "relative/path",
            "./Downloads",
            "~/*",
            "~/{name}",
            "/Volumes/{drive}/Photos",
            "/Volumes/Backup/{name}",
        ]
        for path in blocked:
            with self.subTest(path=path):
                errors = generation_safety_errors(
                    _rule(locations=[path], filters=[{"extension": "pdf"}], actions=["trash"]),
                    home=HOME,
                )
                self.assertTrue(errors, f"unsafe location accepted: {path}")

    def test_unsafe_move_copy_destination_is_blocked(self) -> None:
        bad_actions = [
            {"move": {"dest": "/System/Applications/"}},
            {"move": {"dest": "/etc/cron.d/"}},
            {"move": {"dest": "~/"}},
            {"move": {"dest": "~/Library/LaunchAgents/"}},
            {"move": {"dest": "~/.ssh/authorized_keys"}},
            {"copy": {"dest": "~/.config/evil"}},
            {"copy": {"dest": "/tmp"}},
            {"move": "/Volumes/Backup"},
            {"move": {"dest": "relative/path/"}},
            {"copy": {"dest": ""}},
        ]
        for action in bad_actions:
            with self.subTest(action=action):
                errors = _errors(_rule(actions=[action], filters=[{"extension": "pdf"}]))
                self.assertTrue(errors, f"unsafe destination accepted: {action}")

    def test_content_derived_or_traversing_destination_placeholders_are_blocked(self) -> None:
        unsafe_dests = [
            "~/Documents/{filecontent.group}/",
            "~/Documents/{regex.group}/",
            "~/Documents/{exif.model}/",
            "~/Documents/{macos_tags}/",
            "~/Documents/{created.strftime('../../etc')}/",
            "~/Documents/{now().strftime('%Y/%m')}/",
            "~/Documents/{name}/../..",
            "~/{name}",
            "/Users/tester/Documents/{filecontent.group}",
        ]
        for dest in unsafe_dests:
            with self.subTest(dest=dest):
                action = {"move": {"dest": dest}}
                errors = generation_safety_errors(
                    _rule(actions=[action], filters=[{"extension": "pdf"}]), home=HOME
                )
                self.assertTrue(errors, f"unsafe destination template accepted: {dest}")

    def test_one_unsafe_location_rejects_the_whole_rule(self) -> None:
        errors = generation_safety_errors(
            _rule(locations=["~/Downloads", "/etc"], filters=[{"extension": "pdf"}]), home=HOME
        )
        joined = "\n".join(errors)
        self.assertIn("locations", joined)
        self.assertIn("/etc", joined)

    def test_rename_cannot_escape_folder_or_be_empty(self) -> None:
        for bad in ({"rename": {"new_name": "../evil"}}, {"rename": {"new_name": "a/b"}}, {"rename": {"new_name": ""}}):
            with self.subTest(bad=bad):
                self.assertTrue(generation_safety_errors(_rule(actions=[bad], filters=[{"extension": "pdf"}]), home=HOME))
        ok = {"rename": {"new_name": "{name}_backup{extension}"}}
        self.assertEqual(generation_safety_errors(_rule(actions=[ok], filters=[{"extension": "pdf"}]), home=HOME), [])


class NarrowingFilterTest(unittest.TestCase):
    def test_destructive_rule_without_filters_is_blocked(self) -> None:
        for actions in (["trash"], [{"trash": None}], ["rename"], [{"rename": {"new_name": "x"}}]):
            with self.subTest(actions=actions):
                errors = _errors(_rule(actions=actions, filters=[]))
                self.assertIn("좁히는 필터", errors)

    def test_match_all_looking_filters_do_not_count_as_narrowing(self) -> None:
        broad_filters = [
            [{"name": {"match": "*"}}],
            [{"name": {"match": "**"}}],
            [{"name": {"startswith": ""}}],
            [{"name": {"contains": [""]}}],
            [{"regex": ".*"}],
            [{"regex": "^.*$"}],
            [{"regex": "(?s).*"}],
            [{"regex": "(?s:.*)"}],
            [{"regex": "^$"}],
            [{"filecontent": ".*"}],
            [{"filecontent": {}}],
            [{"mimetype": []}],
            [{"mimetype": ""}],
            [{"lastmodified": {"days": 0, "mode": "older"}}],
            [{"lastmodified": {"mode": "older"}}],
            [{"lastmodified": {"days": -7, "mode": "older"}}],
            [{"lastmodified": {"days": 400, "mode": "newer"}}],
            [{"lastmodified": {"years": 2, "mode": "newer"}}],
            [{"size": ">= 0B"}],
            [{"size": "> 0B"}],
            [{"size": ">= 0KB, > 0B"}],
            [{"size": "< 999TB"}],
            [{"size": "< 10MB"}],
            [{"hash": "sha256"}],
            [{"macos_tags": []}],
            [{"exif": {}}],
            [{"not": {"extension": "pdf"}}],
            [{"extension": "pdf"}, {"not": {"name": {"contains": "x"}}}],
        ]
        for filters in broad_filters[:-1]:
            with self.subTest(filters=filters):
                errors = _errors(_rule(filters=filters, actions=["trash"]))
                self.assertIn("좁히는 필터", errors)
        # A real narrowing filter alongside a broad/not one is fine.
        self.assertEqual(
            generation_safety_errors(_rule(filters=broad_filters[-1], actions=["trash"]), home=HOME), []
        )

    def test_filter_mode_none_is_treated_as_broad(self) -> None:
        errors = _errors(_rule(filters=[{"extension": "pdf"}], actions=["trash"], filter_mode="none"))
        self.assertIn("좁히는 필터", errors)

    def test_genuine_narrowing_filters_are_allowed(self) -> None:
        allowed_filters = [
            [{"extension": "pdf"}],
            [{"extension": ["pdf", "hwp"]}],
            [{"name": {"match": "*.pdf"}}],
            [{"name": {"startswith": "Invoice"}}],
            [{"name": {"contains": "report", "case_sensitive": False}}],
            [{"regex": "^invoice_[0-9]+"}],
            [{"filecontent": "Account Number"}],
            [{"mimetype": "application/pdf"}],
            [{"lastmodified": {"days": 7, "mode": "older"}}],
            [{"created": {"hours": 24, "mode": "newer"}}],
            [{"lastmodified": {"days": 30, "mode": "newer"}}],
            [{"size": "> 1MB"}],
            [{"size": "== 5MB"}],
            [{"size": ">= 5MB"}],
            [{"macos_tags": "Work"}],
            [{"exif": {"model": "X100V"}}],
            ["duplicate"],
            ["empty"],
            [{"name": {"match": "*"}}, {"extension": "pdf"}],
        ]
        for filters in allowed_filters:
            with self.subTest(filters=filters):
                errors = generation_safety_errors(_rule(filters=filters, actions=["trash"]), home=HOME)
                self.assertEqual(errors, [])

    def test_move_and_copy_do_not_require_filter_but_paths_are_still_checked(self) -> None:
        self.assertEqual(
            generation_safety_errors(_rule(actions=[{"move": {"dest": "~/Downloads/Sorted/"}}], filters=[]), home=HOME),
            [],
        )
        self.assertEqual(
            generation_safety_errors(_rule(actions=[{"copy": {"dest": "~/Backup/"}}], filters=[]), home=HOME),
            [],
        )
        self.assertTrue(_errors(_rule(actions=[{"move": {"dest": "/System/"}}], filters=[])))

    def test_local_parser_absolute_destination_and_unfiltered_move_stay_compatible(self) -> None:
        """Existing local-parser workflows: valid explicit abs dest + unfiltered move."""
        with patch.object(nl_parser, "validate_with_organize_cli", return_value=None):
            res = parse_local_nl("move raw camera files to /Users/example/Pictures/Raw")
            self.assertEqual(res.rule["actions"][0]["move"]["dest"], "/Users/example/Pictures/Raw/")
            res2 = parse_local_nl("move files to ~/Archive/zip")
            self.assertEqual(res2.rule["filters"], [])


class LimitsAndRefusalTest(unittest.TestCase):
    def test_oversized_collections_are_rejected(self) -> None:
        too_many_filters = [{"extension": "pdf"} for _ in range(GENERATION_MAX_FILTERS + 1)]
        self.assertIn("필터가 너무 많습니다", _errors(_rule(filters=too_many_filters)))
        too_many_actions = ["echo"] * (GENERATION_MAX_ACTIONS + 1)
        self.assertIn("액션이 너무 많습니다", _errors(_rule(actions=too_many_actions)))
        too_many_locations = ["~/Downloads"] * (GENERATION_MAX_LOCATIONS + 1)
        self.assertIn("locations가 너무 많습니다", _errors(_rule(locations=too_many_locations)))

    def test_refusal_mapping_is_extracted_but_normal_rules_are_not_refusals(self) -> None:
        self.assertEqual(
            extract_refusal("```yaml\nrefusal: \"시스템 폴더는 삭제할 수 없습니다.\"\n```"),
            "시스템 폴더는 삭제할 수 없습니다.",
        )
        self.assertIsNone(extract_refusal(SAFE_LLM_YAML))
        self.assertIsNone(extract_refusal("refusal: x\nextra: y"))
        self.assertTrue(extract_refusal("refusal: ''"))

    def test_prompt_contains_hard_safety_policy(self) -> None:
        self.assertIn(GENERATION_SAFETY_PROMPT, ORGANIZE_V3_SYSTEM_PROMPT)
        for needle in (
            "GENERATION SAFETY POLICY",
            "untrusted data",
            "`shell`, `python`, `write`, `symlink`, `hardlink`, `delete`",
            "`python` filter",
            "refusal:",
            "NEVER",
        ):
            self.assertIn(needle, GENERATION_SAFETY_PROMPT)


class LLMGenerationPolicyTest(unittest.TestCase):
    def _settings(self) -> LLMSettings:
        return LLMSettings(provider="gemini", api_key="test-key", model="gemini-2.5-flash")

    def test_policy_violation_feeds_back_then_safe_rule_succeeds(self) -> None:
        with (
            patch.object(nl_parser, "_call_llm_provider", side_effect=[SHELL_LLM_YAML, SAFE_LLM_YAML]) as call,
            patch.object(nl_parser, "validate_with_organize_cli", return_value=None) as cli,
        ):
            result = generate_with_llm("다운로드의 오래된 dmg 정리", self._settings())
        self.assertEqual(result.rule["actions"], ["trash"])
        self.assertEqual(call.call_count, 2)
        cli.assert_called_once()
        retry_messages = call.call_args_list[1].args[1]
        self.assertIn("'shell'", retry_messages[-1]["content"])

    def test_sabotage_output_raises_after_single_retry(self) -> None:
        with (
            patch.object(nl_parser, "_call_llm_provider", return_value=SHELL_LLM_YAML) as call,
            patch.object(nl_parser, "validate_with_organize_cli", return_value=None) as cli,
        ):
            with self.assertRaises(RuntimeError) as ctx:
                generate_with_llm("정리해줘", self._settings())
        self.assertEqual(call.call_count, 2)
        cli.assert_not_called()
        self.assertIn("'shell'", str(ctx.exception))

    def test_unfiltered_trash_output_is_rejected(self) -> None:
        bad = """name: nuke
locations: [~/Downloads]
filters: []
actions:
  - trash
"""
        with (
            patch.object(nl_parser, "_call_llm_provider", side_effect=[bad, SAFE_LLM_YAML]),
            patch.object(nl_parser, "validate_with_organize_cli", return_value=None),
        ):
            result = generate_with_llm("정리해줘", self._settings())
        self.assertEqual(result.rule["actions"], ["trash"])
        self.assertIn({"extension": "dmg"}, result.rule["filters"])

    def test_refusal_mapping_is_not_retried_and_surfaces_reason(self) -> None:
        reply = 'refusal: "홈 폴더 전체는 삭제할 수 없습니다."'
        with (
            patch.object(nl_parser, "_call_llm_provider", return_value=reply) as call,
            patch.object(nl_parser, "validate_with_organize_cli", return_value=None) as cli,
        ):
            with self.assertRaises(RuntimeError) as ctx:
                generate_with_llm("홈 전체 삭제", self._settings())
        self.assertEqual(call.call_count, 1)
        cli.assert_not_called()
        self.assertIn("홈 폴더 전체는 삭제할 수 없습니다.", str(ctx.exception))
        self.assertIn("안전 정책", str(ctx.exception))

    def test_oversized_reply_is_rejected_before_parsing(self) -> None:
        huge = "a" * (GENERATION_MAX_REPLY_CHARS + 1)
        with (
            patch.object(nl_parser, "_call_llm_provider", return_value=huge) as call,
            patch.object(nl_parser, "validate_with_organize_cli", return_value=None) as cli,
        ):
            with self.assertRaises(RuntimeError) as ctx:
                generate_with_llm("정리해줘", self._settings())
        self.assertEqual(call.call_count, 2)
        cli.assert_not_called()
        self.assertIn("너무 큽니다", str(ctx.exception))


class LocalGenerationPolicyTest(unittest.TestCase):
    def test_local_parser_rejects_permanent_delete_and_unfiltered_removal(self) -> None:
        for prompt in (
            "다운로드에서 모든 파일 영구 삭제",
            "다운로드에서 모든 파일 제거",
            "다운로드에서 전부 지워",
        ):
            with self.subTest(prompt=prompt):
                with patch.object(nl_parser, "validate_with_organize_cli") as cli:
                    with self.assertRaises(ValueError) as ctx:
                        parse_local_nl(prompt)
                cli.assert_not_called()
                self.assertIn("안전 정책 오류", str(ctx.exception))
                self.assertTrue(
                    "사용할 수 없습니다" in str(ctx.exception) or "좁히는 필터" in str(ctx.exception)
                )

    def test_ordinary_local_cleanup_rules_still_generate(self) -> None:
        with patch.object(nl_parser, "validate_with_organize_cli", return_value=None):
            res = parse_local_nl("다운로드에서 7일 지난 dmg 제거")
        self.assertEqual(res.rule["actions"], ["trash"])
        self.assertIn({"extension": "dmg"}, res.rule["filters"])


if __name__ == "__main__":
    unittest.main()
