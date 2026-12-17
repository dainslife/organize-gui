"""Unit tests for the organize v3 syntax harness and local natural-language parser."""

from __future__ import annotations

import os
import unicodedata
import unittest
from unittest import mock

from organize_gui.harness import (
    CATEGORY_ALIASES,
    CATEGORY_EXTENSIONS,
    CATEGORY_LABELS,
    EXTENSION_CATEGORIES,
    KNOWN_EXTENSIONS,
    ORGANIZE_V3_SYSTEM_PROMPT,
    sanitize_and_validate_rule,
)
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

    def test_parse_explicit_data_design_and_regional_document_extensions(self) -> None:
        """Explicitly named formats the LLM harness knows must also work offline."""
        expected = {
            "다운로드에서 hwpx 파일 정리해줘": "hwpx",
            "downloads에서 json 파일 정리해줘": "json",
            "blend 파일 이동해줘": "blend",
            "xcf 파일 정리해줘": "xcf",
            "toml 설정 파일 정리해줘": "toml",
            "html 파일 정리해줘": "html",
        }
        for prompt, ext in expected.items():
            res = parse_local_nl(prompt)
            self.assertIn({"extension": ext}, res.rule["filters"], msg=prompt)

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


class TestFileTypeHarness(unittest.TestCase):
    """Curated extension taxonomy in the LLM prompt and extension repair."""

    def _ext_filter(self, rule: dict) -> object:
        for item in rule.get("filters", []):
            if isinstance(item, dict) and "extension" in item:
                return item["extension"]
        return None

    def _rule(self, filters: list) -> dict:
        return {
            "name": "test",
            "locations": ["~/Downloads"],
            "filters": filters,
            "actions": ["trash"],
        }

    def test_requested_formats_have_expected_categories(self) -> None:
        expected = {
            "json": ("data", "config"),
            "html": ("web", "code"),
            "csv": ("spreadsheets", "data"),
            "toml": ("config",),
            "blend": ("3d",),
            "pptx": ("presentations",),
            "xcf": ("design",),
            "xlsx": ("spreadsheets",),
        }
        for ext, categories in expected.items():
            self.assertEqual(EXTENSION_CATEGORIES.get(ext), categories, msg=ext)
            self.assertIn(ext, KNOWN_EXTENSIONS)

    def test_regional_and_non_mainstream_documents_are_in_taxonomy(self) -> None:
        documents = set(CATEGORY_EXTENSIONS["documents"])
        for ext in ("pdf", "docx", "odt", "rtf", "pages", "wpd", "abw", "xps", "oxps",
                    "hwp", "hwpx", "hwt", "hml", "gul", "jtd", "jtt", "wps", "wpt", "ofd", "caj", "ceb"):
            self.assertIn(ext, documents, msg=ext)
        self.assertTrue({"cell", "et", "ett", "numbers", "ods"} <= set(CATEGORY_EXTENSIONS["spreadsheets"]))
        self.assertTrue({"show", "dps", "dpt", "key", "odp"} <= set(CATEGORY_EXTENSIONS["presentations"]))
        self.assertTrue({"alz", "egg"} <= set(CATEGORY_EXTENSIONS["archives"]))
        self.assertTrue({"epub", "mobi", "azw3", "fb2", "djvu", "cbz", "cbr"} <= set(CATEGORY_EXTENSIONS["ebooks"]))
        self.assertIn("kra", CATEGORY_EXTENSIONS["design"])
        self.assertIn("odg", CATEGORY_EXTENSIONS["design"])
        self.assertIn("c4d", CATEGORY_EXTENSIONS["3d"])

    def test_taxonomy_data_is_consistent(self) -> None:
        self.assertEqual(set(CATEGORY_EXTENSIONS), set(CATEGORY_ALIASES))
        self.assertEqual(set(CATEGORY_EXTENSIONS), set(CATEGORY_LABELS))
        aliases: dict[str, str] = {}
        for category, values in CATEGORY_EXTENSIONS.items():
            self.assertEqual(len(values), len(set(values)), f"duplicate extension in {category}")
        for category, values in CATEGORY_ALIASES.items():
            for alias in values:
                key = " ".join(alias.lower().split())
                self.assertNotIn(key, aliases, f"duplicate alias {alias!r}")
                aliases[key] = category
                self.assertNotIn(key, KNOWN_EXTENSIONS, f"alias collides with extension: {alias!r}")

    def test_prompt_contains_category_taxonomy_and_regional_formats(self) -> None:
        self.assertIn("FILE TYPE CATEGORIES", ORGANIZE_V3_SYSTEM_PROMPT)
        self.assertIn("NEVER put a category word", ORGANIZE_V3_SYSTEM_PROMPT)
        docs_line = next(
            line for line in ORGANIZE_V3_SYSTEM_PROMPT.splitlines()
            if line.strip().startswith("- documents [")
        )
        for ext in ("hwp", "hwpx", "jtd", "wps", "ofd", "pages", "wpd", "xps"):
            self.assertIn(ext, docs_line, msg=ext)
        self.assertIn("Korean Hancom hwp/hwpx", ORGANIZE_V3_SYSTEM_PROMPT)
        self.assertIn("Japanese Ichitaro jtd/jtt", ORGANIZE_V3_SYSTEM_PROMPT)
        self.assertIn("Chinese Kingsoft WPS", ORGANIZE_V3_SYSTEM_PROMPT)
        for key in CATEGORY_EXTENSIONS:
            self.assertIn(f"- {key} [", ORGANIZE_V3_SYSTEM_PROMPT)

    def test_single_named_formats_stay_single_without_warning(self) -> None:
        for ext in ("json", "html", "csv", "toml", "blend", "pptx", "xcf", "xlsx", "hwp", "hwpx"):
            rule, warnings, errors = sanitize_and_validate_rule(self._rule([{"extension": ext}]))
            self.assertEqual(errors, [], msg=ext)
            self.assertEqual(self._ext_filter(rule), ext, msg=ext)
            self.assertFalse(any("카테고리" in w or "분류 목록" in w for w in warnings), msg=(ext, warnings))

    def test_extension_tokens_are_normalized_and_deduped(self) -> None:
        rule, warnings, errors = sanitize_and_validate_rule(
            self._rule([{"extension": [".PDF", "*.docx", "tar.gz", "pdf"]}])
        )
        self.assertEqual(errors, [])
        self.assertEqual(self._ext_filter(rule), ["pdf", "docx", "gz"])
        joined = "\n".join(warnings)
        self.assertIn(".PDF", joined)
        self.assertIn("tar.gz", joined)
        self.assertNotIn("분류 목록에 없는", joined)

    def test_comma_string_and_deprecated_plural_are_repaired(self) -> None:
        rule, warnings, errors = sanitize_and_validate_rule(
            self._rule([{"extensions": "PDF, .hwp"}])
        )
        self.assertEqual(errors, [])
        self.assertEqual(self._ext_filter(rule), ["pdf", "hwp"])
        joined = "\n".join(warnings)
        self.assertIn("extensions", joined)
        self.assertIn("쉼표", joined)

    def test_category_words_expand_to_full_extension_lists(self) -> None:
        cases = {
            "documents": "documents",
            "문서": "documents",
            "文書": "documents",
            "spreadsheets": "spreadsheets",
            "스프레드시트": "spreadsheets",
            "slides": "presentations",
            "발표자료": "presentations",
            "전자책": "ebooks",
            "디자인": "design",
            "3D": "3d",
            "이미지": "images",
            "음악": "audio",
            "영상": "video",
            "압축": "archives",
            "데이터": "data",
            "설정": "config",
            "웹": "web",
            "코드": "code",
            "폰트": "fonts",
            "설치파일": "disk_images_installers",
            "이메일": "email",
            "연락처": "calendars_contacts",
            "자막": "subtitles",
            "임시파일": "temporary",
        }
        for token, category in cases.items():
            rule, warnings, errors = sanitize_and_validate_rule(
                self._rule([{"extension": token}])
            )
            self.assertEqual(errors, [], msg=(token, errors))
            self.assertEqual(
                self._ext_filter(rule),
                list(CATEGORY_EXTENSIONS[category]),
                msg=token,
            )
            self.assertTrue(any("자동 확장" in w for w in warnings), msg=(token, warnings))

    def test_category_can_mix_with_explicit_extensions_without_duplicates(self) -> None:
        rule, warnings, errors = sanitize_and_validate_rule(
            self._rule([{"extension": ["pdf", "문서", "hwp", "pdf"]}])
        )
        self.assertEqual(errors, [])
        expected = ["pdf"] + [e for e in CATEGORY_EXTENSIONS["documents"] if e != "pdf"]
        self.assertEqual(self._ext_filter(rule), expected)
        self.assertEqual(len(expected), len(set(expected)))
        self.assertTrue(any("자동 확장" in w for w in warnings))
        self.assertIn("hwp", self._ext_filter(rule))

    def test_unknown_extension_warns_but_is_kept(self) -> None:
        rule, warnings, errors = sanitize_and_validate_rule(self._rule([{"extension": "foo"}]))
        self.assertEqual(errors, [])
        self.assertEqual(self._ext_filter(rule), "foo")
        self.assertTrue(any("분류 목록에 없는 확장자" in w and "foo" in w for w in warnings))

    def test_invalid_extension_values_are_errors(self) -> None:
        cases = [
            [{"extension": []}],
            [{"extension": 123}],
            [{"extension": [1]}],
            [{"extension": ""}],
            [{"extension": "zip files"}],
            [{"extension": {"name": "pdf"}}],
            ["extension"],
        ]
        for filters in cases:
            _rule, _warnings, errors = sanitize_and_validate_rule(self._rule(filters))
            self.assertTrue(errors, msg=f"expected error for {filters!r}")
            self.assertTrue(
                any("extension" in e for e in errors),
                msg=f"no extension error for {filters!r}: {errors}",
            )


if __name__ == "__main__":
    unittest.main()
