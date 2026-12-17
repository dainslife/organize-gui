"""Tests for the external harness dependency, integrity pin, and custom harnesses."""

from __future__ import annotations

import json
import os
import shutil
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import organize_harness

from organize_gui import harness_runtime, nl_parser
from organize_gui.harness_runtime import (
    HARNESS_MANIFEST_PATH,
    HarnessError,
    HarnessIntegrityError,
    HarnessLoadError,
    HarnessSettings,
    compute_harness_digest,
    create_custom_harness_file,
    load_harness,
    load_harness_settings,
    save_harness_settings,
    verify_builtin_harness,
)

ROOT = Path(__file__).resolve().parent.parent
# The harness is an external Git dependency; tests inspect the installed package.
PACKAGE_SRC = Path(organize_harness.__file__).resolve().parent

CUSTOM_HARNESS = '''\
from organize_harness import (
    extract_refusal as builtin_extract_refusal,
    generation_safety_errors as builtin_generation_safety_errors,
    sanitize_and_validate_rule as builtin_sanitize_and_validate_rule,
)

HARNESS_API_VERSION = 1
__version__ = "custom-test"
SYSTEM_PROMPT = "CUSTOM HARNESS PROMPT"
MAX_REPLY_CHARS = 12000


def sanitize_and_validate_rule(raw):
    rule, warnings, errors = builtin_sanitize_and_validate_rule(raw)
    warnings.append("custom harness used")
    return rule, warnings, errors


def generation_safety_errors(rule, *, home=None):
    errors = builtin_generation_safety_errors(rule, home=home)
    if str(rule.get("name", "")).startswith("CUSTOM_BLOCK"):
        errors.append("custom harness blocked")
    return errors


def extract_refusal(text):
    return builtin_extract_refusal(text)
'''

SAFE_LLM_YAML = """name: Old dmg cleanup
locations: [~/Downloads]
filters:
  - extension: dmg
  - lastmodified: {days: 7, mode: older}
actions:
  - trash
"""


class BuiltinIntegrityTest(unittest.TestCase):
    def test_pinned_manifest_matches_package_and_builtin_loads(self) -> None:
        package_dir, manifest = verify_builtin_harness()
        self.assertEqual(package_dir.name, "organize_harness")
        self.assertEqual(manifest["package"], "organize-harness")
        self.assertEqual(manifest["sha256"], compute_harness_digest(PACKAGE_SRC))
        harness = load_harness(HarnessSettings())
        self.assertEqual(harness.kind, "builtin")
        self.assertEqual(harness.version, "1.0.0")
        self.assertIn("FILE TYPE CATEGORIES", harness.system_prompt)
        self.assertEqual(harness.max_reply_chars, 32000)
        rule, warnings, errors = harness.sanitize_and_validate_rule(SAFE_LLM_YAML)
        self.assertEqual(errors, [])
        self.assertEqual(rule["actions"], ["trash"])
        self.assertEqual(harness.generation_safety_errors(rule), [])
        self.assertEqual(harness.extract_refusal('refusal: "nope"'), "nope")

    def test_tampered_package_is_rejected_by_pinned_digest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            pkg = tmp_path / "organize_harness"
            shutil.copytree(PACKAGE_SRC, pkg)
            manifest = json.loads(HARNESS_MANIFEST_PATH.read_text(encoding="utf-8"))
            manifest_path = tmp_path / "harness_manifest.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            # Untampered copy verifies.
            verify_builtin_harness(package_dir=pkg, manifest_path=manifest_path)
            # A one-byte sabotage changes the digest and must fail.
            with (pkg / "__init__.py").open("a", encoding="utf-8") as fp:
                fp.write("\n# tampered\n")
            with self.assertRaises(HarnessIntegrityError):
                verify_builtin_harness(package_dir=pkg, manifest_path=manifest_path)
            # Explicitly re-pinning the tampered digest would allow it; the app
            # pin is only as strong as the distributed manifest.
            manifest["sha256"] = compute_harness_digest(pkg)
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            verify_builtin_harness(package_dir=pkg, manifest_path=manifest_path)

    def test_risk_assessment_uses_verified_builtin_harness(self) -> None:
        risk = harness_runtime.assess_rule_risk(
            {"locations": ["~/Downloads"], "filters": [{"extension": "pdf"}], "actions": ["delete"]},
            home=Path("/Users/tester"),
        )
        self.assertTrue(risk.catastrophic)
        self.assertIn("delete", risk.permanent_loss)


class HarnessSettingsTest(unittest.TestCase):
    def test_roundtrip_defaults_and_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "harness.json"
            self.assertEqual(load_harness_settings(path), HarnessSettings())
            save_harness_settings(HarnessSettings(mode="custom", custom_path="  ~/my_harness.py  "), path)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(
                load_harness_settings(path),
                HarnessSettings(mode="custom", custom_path="~/my_harness.py"),
            )
            path.write_text("{broken", encoding="utf-8")
            self.assertEqual(load_harness_settings(path), HarnessSettings())

    def test_invalid_mode_is_rejected_on_save(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                save_harness_settings(HarnessSettings(mode="evil"), Path(tmp) / "harness.json")


class CustomHarnessTest(unittest.TestCase):
    def _write_harness(self, tmp: Path, content: str = CUSTOM_HARNESS) -> Path:
        path = tmp / "my_harness.py"
        path.write_text(content, encoding="utf-8")
        return path

    def test_custom_harness_loads_and_exposes_contract(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_harness(Path(tmp))
            harness = load_harness(HarnessSettings(mode="custom", custom_path=str(path)))
            self.assertEqual(harness.kind, "custom")
            self.assertEqual(harness.origin, str(path.resolve()))
            self.assertEqual(harness.system_prompt, "CUSTOM HARNESS PROMPT")
            self.assertEqual(harness.max_reply_chars, 12000)
            rule, warnings, errors = harness.sanitize_and_validate_rule(SAFE_LLM_YAML)
            self.assertEqual(errors, [])
            self.assertIn("custom harness used", warnings)

    def test_custom_harness_object_via_harness_attribute(self) -> None:
        content = '''\
class _Impl:
    HARNESS_API_VERSION = 1
    SYSTEM_PROMPT = "OBJECT PROMPT"
    MAX_REPLY_CHARS = 1000
    def sanitize_and_validate_rule(self, raw):
        return ({"name": "x"}, ["object-harness"], [])
    def generation_safety_errors(self, rule, *, home=None):
        return []
    def extract_refusal(self, text):
        return None

HARNESS = _Impl()
'''
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_harness(Path(tmp), content)
            harness = load_harness(HarnessSettings(mode="custom", custom_path=str(path)))
            self.assertEqual(harness.system_prompt, "OBJECT PROMPT")
            self.assertEqual(harness.sanitize_and_validate_rule("x")[1], ["object-harness"])

    def test_missing_invalid_or_incompatible_custom_harness_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            with self.assertRaises(HarnessLoadError):
                load_harness(HarnessSettings(mode="custom", custom_path=str(tmp_path / "missing.py")))
            with self.assertRaises(HarnessLoadError):
                load_harness(HarnessSettings(mode="custom", custom_path=""))
            broken = tmp_path / "broken.py"
            broken.write_text("raise RuntimeError('boom')\n", encoding="utf-8")
            with self.assertRaises(HarnessLoadError):
                load_harness(HarnessSettings(mode="custom", custom_path=str(broken)))
            missing_api = tmp_path / "missing_api.py"
            missing_api.write_text("HARNESS_API_VERSION = 1\nSYSTEM_PROMPT = 'x'\n", encoding="utf-8")
            with self.assertRaises(HarnessLoadError):
                load_harness(HarnessSettings(mode="custom", custom_path=str(missing_api)))
            wrong_version = tmp_path / "wrong_version.py"
            wrong_version.write_text(
                CUSTOM_HARNESS.replace("HARNESS_API_VERSION = 1", "HARNESS_API_VERSION = 99"),
                encoding="utf-8",
            )
            with self.assertRaises(HarnessLoadError):
                load_harness(HarnessSettings(mode="custom", custom_path=str(wrong_version)))


class CustomHarnessTemplateTest(unittest.TestCase):
    def test_create_writes_unique_private_loadable_templates_under_directory(self) -> None:
        import py_compile

        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "OrGui" / "harnesses"
            first = create_custom_harness_file(directory)
            self.assertEqual(first, (directory / "custom_harness.py").resolve())
            self.assertEqual(stat.S_IMODE(first.stat().st_mode), 0o600)
            source = first.read_text(encoding="utf-8")
            self.assertIn("HARNESS_API_VERSION", source)
            self.assertIn("SYSTEM_PROMPT", source)
            py_compile.compile(str(first), doraise=True)
            harness = load_harness(HarnessSettings(mode="custom", custom_path=str(first)))
            self.assertEqual(harness.kind, "custom")
            self.assertEqual(harness.version, "my-harness-1")
            self.assertIn("GENERATION SAFETY POLICY", harness.system_prompt)

            second = create_custom_harness_file(directory)
            self.assertEqual(second, (directory / "custom_harness_2.py").resolve())
            self.assertTrue(first.is_file() and second.is_file())

    def test_default_directory_is_app_harnesses_config_area(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "harnesses"
            with patch.object(harness_runtime, "migrated_config_path", return_value=target) as mock:
                created = create_custom_harness_file()
            mock.assert_called_once_with("harnesses")
            self.assertEqual(created, (target / "custom_harness.py").resolve())


class CustomHarnessIntegrationTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp_path = Path(self._tmp.name)
        self.custom_path = self.tmp_path / "my_harness.py"
        self.custom_path.write_text(CUSTOM_HARNESS, encoding="utf-8")
        self.settings_path = self.tmp_path / "harness.json"
        save_harness_settings(
            HarnessSettings(mode="custom", custom_path=str(self.custom_path)), self.settings_path
        )
        self._patcher = patch.object(harness_runtime, "HARNESS_SETTINGS_PATH", self.settings_path)
        self._patcher.start()
        self.addCleanup(self._patcher.stop)

    def test_llm_generation_uses_custom_prompt_and_sanitizer(self) -> None:
        captured: list[list[dict[str, str]]] = []

        def fake_call(_settings, messages):
            captured.append([dict(m) for m in messages])
            return SAFE_LLM_YAML

        with (
            patch.object(nl_parser, "_call_llm_provider", side_effect=fake_call),
            patch.object(nl_parser, "validate_with_organize_cli", return_value=None),
        ):
            result = nl_parser.generate_with_llm(
                "다운로드 오래된 dmg 정리",
                nl_parser.LLMSettings(provider="gemini", api_key="k"),
            )
        self.assertEqual(captured[0][0]["content"], "CUSTOM HARNESS PROMPT")
        self.assertIn("custom harness used", result.warnings)
        self.assertEqual(result.rule["actions"], ["trash"])

    def test_local_parser_uses_custom_harness_policy(self) -> None:
        with patch.object(nl_parser, "validate_with_organize_cli", return_value=None):
            res = nl_parser.parse_local_nl("다운로드에서 7일 지난 dmg 제거")
            self.assertIn("custom harness used", res.warnings)
            with self.assertRaises(ValueError) as ctx:
                nl_parser.parse_local_nl("CUSTOM_BLOCK 다운로드에서 7일 지난 dmg 제거")
        self.assertIn("custom harness blocked", str(ctx.exception))

    def test_custom_harness_does_not_disable_builtin_fatfinger_guard(self) -> None:
        risk = harness_runtime.assess_rule_risk(
            {"locations": ["~/Downloads"], "filters": [{"extension": "pdf"}], "actions": ["delete"]},
            home=Path("/Users/tester"),
        )
        self.assertTrue(risk.catastrophic)
        self.assertIn("delete", risk.permanent_loss)

    def test_provider_payloads_use_system_prompt_from_messages(self) -> None:
        messages = [
            {"role": "system", "content": "CUSTOM PROMPT FOR PROVIDER"},
            {"role": "user", "content": "hi"},
        ]
        payloads: list[dict] = []

        def fake_post(_url, _headers, payload):
            payloads.append(payload)
            return {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}

        with patch.object(nl_parser, "_http_post_json", side_effect=fake_post):
            nl_parser._call_llm_provider(
                nl_parser.LLMSettings(provider="gemini", api_key="k"), messages
            )
        self.assertEqual(payloads[-1]["systemInstruction"]["parts"][0]["text"], "CUSTOM PROMPT FOR PROVIDER")

        def fake_post_anthropic(_url, _headers, payload):
            payloads.append(payload)
            return {"content": [{"type": "text", "text": "ok"}]}

        with patch.object(nl_parser, "_http_post_json", side_effect=fake_post_anthropic):
            nl_parser._call_llm_provider(
                nl_parser.LLMSettings(provider="anthropic", api_key="k"), messages
            )
        self.assertEqual(payloads[-1]["system"], "CUSTOM PROMPT FOR PROVIDER")


class BuiltinRestoredTest(unittest.TestCase):
    def test_default_builtin_after_custom(self) -> None:
        harness = harness_runtime.load_harness(HarnessSettings())
        self.assertEqual(harness.kind, "builtin")
        self.assertIn("GENERATION SAFETY POLICY", harness.system_prompt)


if __name__ == "__main__":
    unittest.main()
