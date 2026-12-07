"""Unit tests for i18n (ko / en / ja) translations and language persistence."""

from __future__ import annotations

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


if __name__ == "__main__":
    unittest.main()
