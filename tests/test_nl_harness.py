"""Unit tests for the organize v3 syntax harness and local natural-language parser."""

from __future__ import annotations

import os
import unicodedata
import unittest
from unittest import mock

from organize_gui.harness import sanitize_and_validate_rule
from organize_gui.nl_parser import LLMSettings, PROVIDER_CATALOG, parse_local_nl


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
        """'빈 폴더' prompts must yield the `empty` filter, not an unfiltered dirs rule."""
        res = parse_local_nl("바탕화면의 빈 폴더들 제거")
        self.assertEqual(res.rule["targets"], "dirs")
        self.assertIn("empty", res.rule["filters"])
        self.assertEqual(res.rule["actions"], ["trash"])

    def test_parse_english_move_to_dest(self) -> None:
        """English 'to <path>' must become the move destination, never a source."""
        res = parse_local_nl("move all png files from downloads to ~/Desktop/Sorted")
        self.assertEqual(res.rule["locations"], ["~/Downloads"])
        self.assertEqual(
            res.rule["actions"],
            [{"move": {"dest": "~/Desktop/Sorted/", "on_conflict": "rename_new"}}],
        )

    def test_slash_phrases_and_dates_not_treated_as_paths(self) -> None:
        """Phrases like '24/7', 'PDF/DOCX', and '2026/12/07' must not become source locations."""
        for prompt in ("24/7 자동으로 정리해줘", "PDF/DOCX 정리해줘", "2026/12/07 백업 정리"):
            res = parse_local_nl(prompt)
            self.assertEqual(res.rule["locations"], ["~/Downloads"], msg=f"Failed for: {prompt}")

    def test_parse_absolute_path_destination_still_works(self) -> None:
        res = parse_local_nl("move raw camera files to /Users/example/Pictures/Raw")
        self.assertEqual(res.rule["locations"], ["~/Downloads"])
        self.assertEqual(
            res.rule["actions"],
            [{"move": {"dest": "/Users/example/Pictures/Raw/", "on_conflict": "rename_new"}}],
        )

    def test_parse_screenshot_move_and_size(self) -> None:
        res = parse_local_nl("바탕화면의 5MB 이상 png 스크린샷을 ~/Desktop/Screenshots로 이동")
        self.assertEqual(res.rule["locations"], ["~/Desktop"])
        self.assertIn({"extension": "png"}, res.rule["filters"])
        self.assertIn({"size": ">= 5MB"}, res.rule["filters"])
        korean = "스크린샷"
        self.assertIn(
            {"name": {"contains": ["Screenshot", korean, unicodedata.normalize("NFD", korean)]}},
            res.rule["filters"],
        )
        self.assertEqual(
            res.rule["actions"],
            [{"move": {"dest": "~/Desktop/Screenshots/", "on_conflict": "rename_new"}}],
        )


class TestLLMProviderCatalog(unittest.TestCase):
    def test_all_providers_resolve_default_and_custom_endpoints(self) -> None:
        for prov in ("gemini", "openai", "anthropic", "openrouter", "grok", "opencode_go", "ollama", "openai_compat"):
            self.assertIn(prov, PROVIDER_CATALOG)
            s = LLMSettings(provider=prov, model="", base_url="")
            self.assertTrue(s.resolved_base_url().startswith("http"))
            self.assertTrue(len(s.resolved_model()) > 0)

        custom = LLMSettings(
            provider="anthropic",
            model="claude-sonnet-4-0",
            base_url="https://proxy.example.com/v1/",
        )
        self.assertEqual(custom.resolved_base_url(), "https://proxy.example.com/v1")

    def test_grok_provider_catalog_and_env_fallback(self) -> None:
        meta = PROVIDER_CATALOG["grok"]
        self.assertEqual(meta["label"], "xAI Grok")
        self.assertEqual(meta["default_base_url"], "https://api.x.ai/v1")
        self.assertEqual(meta["env_var"], "XAI_API_KEY")
        self.assertTrue(meta["requires_key"])
        self.assertTrue(len(meta["models"]) > 0)

        with mock.patch.dict(os.environ, {"XAI_API_KEY": "env-key-123"}):
            s = LLMSettings(provider="grok", api_key="")
            self.assertEqual(s.resolved_api_key(), "env-key-123")

    def test_grok_missing_key_raises_before_network(self) -> None:
        from unittest.mock import patch
        from organize_gui.nl_parser import _call_llm_provider

        settings = LLMSettings(provider="grok", api_key="", model="grok-4.6")
        with mock.patch.dict(os.environ, {}, clear=True), \
                patch("organize_gui.nl_parser._http_post_json") as no_net:
            with self.assertRaises(ValueError):
                _call_llm_provider(settings, [{"role": "user", "content": "hi"}])
        no_net.assert_not_called()

    def test_opencode_go_default_base_url_is_inference_go(self) -> None:
        self.assertEqual(
            PROVIDER_CATALOG["opencode_go"]["default_base_url"],
            "https://opencode.ai/inference/go",
        )

    def test_endpoint_join_and_ssl_context(self) -> None:
        from organize_gui.nl_parser import _build_ssl_context, _join_endpoint

        self.assertEqual(
            _join_endpoint("https://opencode.ai/inference/go/openai/v1", "/chat/completions"),
            "https://opencode.ai/inference/go/openai/v1/chat/completions",
        )
        self.assertEqual(
            _join_endpoint("https://opencode.ai/inference/go/openai/v1/chat/completions", "/chat/completions"),
            "https://opencode.ai/inference/go/openai/v1/chat/completions",
        )
        ctx = _build_ssl_context()
        self.assertGreater(ctx.cert_store_stats()["x509_ca"], 0)

    def test_opencode_go_sends_session_header(self) -> None:
        from unittest.mock import patch
        from organize_gui.nl_parser import _call_llm_provider

        captured: dict[str, object] = {}

        def fake_post(url: str, headers: dict[str, str], payload: dict[str, object]) -> dict[str, object]:
            captured["url"] = url
            captured["headers"] = headers
            return {"choices": [{"message": {"content": "name: test\nlocations: [~/Downloads]\nactions: [trash]"}}]}

        settings = LLMSettings(provider="opencode_go", api_key="sk-test", model="deepseek-v4.1-flash")
        with patch("organize_gui.nl_parser._http_post_json", side_effect=fake_post):
            _call_llm_provider(settings, [{"role": "user", "content": "hi"}])

        headers = captured["headers"]
        assert isinstance(headers, dict)
        self.assertIn("x-opencode-session", headers)
        self.assertTrue(str(headers["x-opencode-session"]).startswith("organize-gui-"))


    def test_list_shaped_targets_and_filter_mode_reported_not_crash(self) -> None:
        """LLM may wrap scalars in lists (targets: [files]). The harness must
        report a validation error instead of crashing on set membership
        (TypeError: cannot use 'list' as a set element on CPython 3.13+).
        """
        for field, value in (("targets", ["files"]), ("filter_mode", ["all"])):
            rule = {"name": "x", "locations": ["~/Downloads"], field: value, "actions": ["trash"]}
            _rule, _warnings, errors = sanitize_and_validate_rule(rule)
            self.assertTrue(any(field in e for e in errors), f"no error for {field}: {errors}")


if __name__ == "__main__":
    unittest.main()
