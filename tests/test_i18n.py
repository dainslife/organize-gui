"""Unit tests for i18n (ko / en / ja) translations and language persistence."""

from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

from organize_gui.i18n import (
    DONATE_URL,
    REPO_URL,
    TRANSLATIONS,
    UPSTREAM_URL,
    get_manual,
    load_language,
    save_language,
    tr,
)


class TestI18n(unittest.TestCase):
    def test_all_languages_share_same_translation_keys(self) -> None:
        ko_keys = set(TRANSLATIONS["ko"].keys())
        for lang in ("en", "ja"):
            self.assertEqual(set(TRANSLATIONS[lang].keys()), ko_keys)
            self.assertIn("Gemini Neon", tr(lang, "settings_lang_note"))
            self.assertIn("Gemini Neon", get_manual(lang))

    def test_save_and_load_language(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ui.json"
            self.assertEqual(load_language(path), "ko")
            save_language("ja", path)
            self.assertEqual(load_language(path), "ja")
            save_language("en", path)
            self.assertEqual(load_language(path), "en")

    def test_repo_links_are_valid_https(self) -> None:
        self.assertEqual(REPO_URL, "https://github.com/dainslife/organize-gui")
        self.assertEqual(UPSTREAM_URL, "https://github.com/tfeldmann/organize")

    def test_donate_url_and_key(self) -> None:
        self.assertEqual(DONATE_URL, "https://github.com/sponsors/dainslife")
        for lang in ("ko", "en", "ja"):
            self.assertIn("btn_open_donate", TRANSLATIONS[lang])

    def test_engine_status_and_error_keys_exist_in_every_language(self) -> None:
        """These keys are built dynamically as f"engine_err_{code}"."""
        from organize_gui.engine import EngineError, EngineSource

        required = {
            "settings_engine",
            "settings_engine_status",
            "settings_engine_path",
            "settings_engine_browse",
            "settings_engine_save",
            "settings_engine_reset",
            "settings_engine_note",
            "settings_attribution",
            "settings_versions",
            "settings_versions_no_engine",
            "engine_status",
            "engine_status_missing",
            "engine_validation_title",
            "engine_startup_fallback",
            "engine_startup_missing",
            "engine_saved_title",
            "engine_saved_body",
            "engine_reset_title",
            "engine_reset_body",
            "engine_launchd_resynced",
            "engine_launchd_resync_failed",
        }
        required |= {f"engine_source_{source.value}" for source in EngineSource}
        required |= {f"engine_err_{error.value}" for error in EngineError}
        for lang in ("ko", "en", "ja"):
            self.assertEqual(required - set(TRANSLATIONS[lang]), set(), lang)

    def test_every_tr_key_used_in_gui_exists(self) -> None:
        """A typo'd tr() key silently renders the raw key string in the UI."""
        source = Path(__file__).resolve().parent.parent / "organize_gui" / "gui.py"
        used = set(re.findall(r'tr\(\s*self\.lang,\s*"([a-z0-9_]+)"', source.read_text(encoding="utf-8")))
        self.assertTrue(used, "no tr() calls found in gui.py")
        self.assertEqual(used - set(TRANSLATIONS["ko"]), set())

    def test_translations_format_placeholders_render(self) -> None:
        """tr() uses str.format — a broken {token} crashes the UI at click time."""
        for lang, table in TRANSLATIONS.items():
            for key, text in table.items():
                tokens = set(re.findall(r"\{([a-z0-9_]+)\}", text))
                with self.subTest(lang=lang, key=key):
                    text.format(**{t: "x" for t in tokens})


class WeekdayNamesTest(unittest.TestCase):
    def test_every_language_has_seven_unique_days_sunday_first(self) -> None:
        from organize_gui.i18n import TRANSLATIONS, weekday_names
        from organize_gui.scheduler_launchd import WEEKDAY_LABELS

        for lang in TRANSLATIONS:
            with self.subTest(lang=lang):
                names = weekday_names(lang)
                self.assertEqual(len(set(names)), 7)
        # Korean keeps the scheduler's existing labels and launchd numbering.
        self.assertEqual(list(weekday_names("ko")), [label for _, label in WEEKDAY_LABELS])
        self.assertEqual(weekday_names("en")[0], "Sunday")


if __name__ == "__main__":
    unittest.main()
