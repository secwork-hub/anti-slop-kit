#!/usr/bin/env python3
"""Mixed-language routing tests for detect_lang_with_confidence."""

import pathlib
import unittest

from tools.aslint.common import detect_lang_with_confidence

ROOT = pathlib.Path(__file__).resolve().parents[1]


def english(words=40):
    return ("The proxy restarts and the logs show the state that the "
            "operator can check before the deploy. ") * (words // 15 + 1)


class TestMixedLanguageRouting(unittest.TestCase):

    def test_pure_cyrillic_routes_ru_at_full_confidence(self):
        lang, conf, warning = detect_lang_with_confidence(
            "Настройка выполняется через конфигурацию.")
        self.assertEqual(lang, "ru")
        self.assertEqual(conf, 1.0)
        self.assertIsNone(warning)

    def test_cyrillic_majority_with_latin_terms_routes_ru(self):
        text = ("Настройка прокси выполняется через конфигурацию, "
                "а логи пишутся на диск. ") * 4
        text += "proxy config debug "
        lang, _, _ = detect_lang_with_confidence(text)
        self.assertEqual(lang, "ru")

    def test_english_doc_with_quoted_russian_term_routes_en(self):
        text = english() + "The style guide names one banned pattern: канцелярит."
        lang, _, warning = detect_lang_with_confidence(text)
        self.assertEqual(lang, "en")
        # ~1% Cyrillic letters: a quoted term, below the warning threshold.
        self.assertIsNone(warning)

    def test_mixed_doc_warns_about_embedded_cyrillic(self):
        # ~10% Cyrillic letters: above the warning threshold, below routing.
        text = english() + "канцелярит отглагольный номинализация " * 6
        lang, _, warning = detect_lang_with_confidence(text)
        self.assertEqual(lang, "en")
        self.assertIsNotNone(warning)
        self.assertIn("Cyrillic", warning)

    def test_fifty_fifty_routes_ru(self):
        lang, conf, _ = detect_lang_with_confidence("а" * 50 + "a" * 50)
        self.assertEqual(lang, "ru")
        self.assertEqual(conf, 0.5)

    def test_real_readme_routes_en(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        lang, _, _ = detect_lang_with_confidence(text)
        self.assertEqual(lang, "en")


if __name__ == "__main__":
    unittest.main()
