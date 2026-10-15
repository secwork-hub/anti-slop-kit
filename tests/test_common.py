"""Comprehensive tests for common module.

Part of issue #208: Increase test coverage to 90%+
Ported to unittest so scripts/check.sh collects it (issue #242).
"""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.aslint import common


def emit_out(fn, *args, **kwargs):
    """Run fn() with stdout captured; return the captured text."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        fn(*args, **kwargs)
    return buf.getvalue()


class TestDetectLang(unittest.TestCase):
    """Tests for detect_lang function."""

    def test_detect_english(self):
        """Test detection of English text."""
        text = "This is English text with no Cyrillic characters."
        self.assertEqual(common.detect_lang(text), "en")

    def test_detect_russian(self):
        """Test detection of Russian text."""
        text = "Это русский текст с кириллическими символами."
        self.assertEqual(common.detect_lang(text), "ru")

    def test_detect_mixed_prefers_russian(self):
        """A Cyrillic-majority mix routes to Russian; a quoted word does not."""
        text = ("Это смешанный текст, в котором русские слова составляют "
                "большинство, а proxy и config остаются латиницей.")
        self.assertEqual(common.detect_lang(text), "ru")
        quoted = "This is mostly English text with one quoted word: русский."
        self.assertEqual(common.detect_lang(quoted), "en")

    def test_detect_empty_text(self):
        """Test detection with empty text."""
        text = ""
        self.assertEqual(common.detect_lang(text), "en")  # Default to English

    def test_detect_spanish(self):
        """es routes to the Spanish linter on function-word markers (#1)."""
        text = "El servidor inicia el servicio tras el reinicio del sistema."
        self.assertEqual(common.detect_lang(text), "es")

    def test_detect_german(self):
        """de routes to the German linter on function-word markers (#1)."""
        text = "Der Server startet den Dienst und das System wird neu geladen."
        self.assertEqual(common.detect_lang(text), "de")

    def test_detect_french(self):
        """fr routes to the French linter on function-word markers (#1)."""
        text = "Le serveur démarre le service et le système est prêt pour chaque utilisateur."
        self.assertEqual(common.detect_lang(text), "fr")


class TestDetectLangConfidence(unittest.TestCase):
    """detect_lang_with_confidence: the code, the confidence, and the explicit
    warning that replaces the old silent English fallback (#1)."""

    def test_russian_routes_at_full_confidence(self):
        """Cyrillic is decided by script: ru at confidence 1.0, no warning."""
        lang, conf, warning = common.detect_lang_with_confidence(
            "Это русский текст с кириллическими символами."
        )
        self.assertEqual(lang, "ru")
        self.assertEqual(conf, 1.0)
        self.assertIsNone(warning)

    def test_confident_english_has_no_warning(self):
        """A clear English doc routes to en with no fallback warning."""
        lang, conf, warning = common.detect_lang_with_confidence(
            "This is English text with the system and the service."
        )
        self.assertEqual(lang, "en")
        self.assertGreaterEqual(conf, common.THRESHOLD)
        self.assertIsNone(warning)

    def test_spanish_routes_with_confidence(self):
        """es clears MIN_HITS and THRESHOLD, so it routes with no warning."""
        lang, conf, warning = common.detect_lang_with_confidence(
            "El servidor inicia el servicio tras el reinicio del sistema."
        )
        self.assertEqual(lang, "es")
        self.assertGreaterEqual(conf, common.THRESHOLD)
        self.assertIsNone(warning)

    def test_uncertain_fallback_warns_and_names_override(self):
        """A foreign doc with too little signal falls back to en but says so.

        This is the exact regression the operator flagged: es/de/fr used to
        route to the English linter silently. Now the fallback carries a
        warning naming the detected language and the --lang override.
        """
        lang, conf, warning = common.detect_lang_with_confidence(
            "El proceso para the system is ready."
        )
        self.assertEqual(lang, "en")
        self.assertIsNotNone(warning)
        self.assertIn("--lang es", warning)
        self.assertLess(conf, common.WARN_THRESHOLD)

    def test_no_markers_defaults_to_english_zero_confidence(self):
        """Code-like text with no function words: en at 0.0, nothing to warn."""
        lang, conf, warning = common.detect_lang_with_confidence("42 43 xyz_1 foo()")
        self.assertEqual(lang, "en")
        self.assertEqual(conf, 0.0)
        self.assertIsNone(warning)


class TestLangMarkerDisjointness(unittest.TestCase):
    """LANG_MARKERS sets must stay pairwise disjoint.

    detect_lang_with_confidence builds a token->language index (MARKER_LANG)
    that is only unambiguous while no token appears in two language sets. This
    guards the promise in common.py so a future edit cannot silently make a
    marker ambiguous and misroute a document.
    """

    def test_marker_sets_are_pairwise_disjoint(self):
        langs = sorted(common.LANG_MARKERS)
        for i, a in enumerate(langs):
            for b in langs[i + 1:]:
                overlap = common.LANG_MARKERS[a] & common.LANG_MARKERS[b]
                self.assertEqual(
                    overlap,
                    frozenset(),
                    f"{a} and {b} share markers: {sorted(overlap)}",
                )

    def test_marker_index_has_no_collisions(self):
        """MARKER_LANG collapses nothing: one entry per marker across all sets."""
        total = sum(len(toks) for toks in common.LANG_MARKERS.values())
        self.assertEqual(len(common.MARKER_LANG), total)

    def test_russian_is_decided_by_script_not_markers(self):
        """ru has no marker set; the Cyrillic script decides it."""
        self.assertNotIn("ru", common.LANG_MARKERS)


class TestFidelityTokens(unittest.TestCase):
    """Tests for fidelity_tokens function."""

    def test_extract_numbers(self):
        """Test extraction of numbers."""
        text = "There are 42 items and 3.14 is pi."
        tokens = common.fidelity_tokens(text)

        self.assertIn("numbers", tokens)
        self.assertIn("42", tokens["numbers"])
        self.assertIn("3.14", tokens["numbers"])

    def test_extract_identifiers(self):
        """Test extraction of identifiers with underscores."""
        text = "The config_key and API_VERSION are important."
        tokens = common.fidelity_tokens(text)

        self.assertIn("identifiers", tokens)
        self.assertIn("config_key", tokens["identifiers"])
        self.assertIn("API_VERSION", tokens["identifiers"])

    def test_extract_urls(self):
        """Test extraction of URLs."""
        text = "Visit https://example.com and http://test.org/path."
        tokens = common.fidelity_tokens(text)

        self.assertIn("urls", tokens)
        self.assertIn("https://example.com", tokens["urls"])
        self.assertIn("http://test.org/path", tokens["urls"])

    def test_url_trailing_punctuation_stripped(self):
        """Test that trailing punctuation is stripped from URLs."""
        text = "See https://example.com. and https://test.org!"
        tokens = common.fidelity_tokens(text)

        self.assertIn("https://example.com", tokens["urls"])
        self.assertIn("https://test.org", tokens["urls"])

    def test_empty_text(self):
        """Test with empty text."""
        tokens = common.fidelity_tokens("")

        self.assertEqual(tokens["numbers"], [])
        self.assertEqual(tokens["identifiers"], [])
        self.assertEqual(tokens["urls"], [])

    def test_no_identifiers_without_underscore(self):
        """Test that identifiers without underscore are not extracted."""
        text = "The config and API are important."
        tokens = common.fidelity_tokens(text)

        self.assertNotIn("config", tokens["identifiers"])
        self.assertNotIn("API", tokens["identifiers"])


class TestLostTokens(unittest.TestCase):
    """Tests for lost_tokens function."""

    def test_no_tokens_lost(self):
        """Test when no tokens are lost."""
        source = "The API_VERSION is 2.0 at https://api.com."
        transmitted = "The API_VERSION remains 2.0 at https://api.com."

        lost = common.lost_tokens(source, transmitted)

        self.assertEqual(lost["numbers"], [])
        self.assertEqual(lost["identifiers"], [])
        self.assertEqual(lost["urls"], [])

    def test_number_lost(self):
        """Test when a number is lost."""
        source = "Version 2.0 and 3.0 are available."
        transmitted = "Version 2.0 is available."

        lost = common.lost_tokens(source, transmitted)

        self.assertIn("3.0", lost["numbers"])

    def test_identifier_lost(self):
        """Test when an identifier is lost."""
        source = "Use config_key and api_secret."
        transmitted = "Use config_key."

        lost = common.lost_tokens(source, transmitted)

        self.assertIn("api_secret", lost["identifiers"])

    def test_url_lost(self):
        """Test when a URL is lost."""
        source = "Visit https://example.com and https://test.org."
        transmitted = "Visit https://example.com."

        lost = common.lost_tokens(source, transmitted)

        self.assertIn("https://test.org", lost["urls"])

    def test_multiple_tokens_lost(self):
        """Test when multiple tokens are lost."""
        source = "Version 2.0 uses config_key at https://api.com."
        transmitted = "The system works."

        lost = common.lost_tokens(source, transmitted)

        self.assertIn("2.0", lost["numbers"])
        self.assertIn("config_key", lost["identifiers"])
        self.assertIn("https://api.com", lost["urls"])


class TestLintText(unittest.TestCase):
    """Tests for lint_text function."""

    def test_lint_text_with_auto_detect(self):
        """Test lint_text with automatic language detection."""
        text = "# Test\n\nThis is English text."
        lang, result = common.lint_text(text)

        self.assertEqual(lang, "en")
        self.assertIsInstance(result, dict)

    def test_lint_text_with_explicit_lang(self):
        """Test lint_text with explicit language."""
        text = "# Test\n\nThis is English text."
        lang, result = common.lint_text(text, lang="en")

        self.assertEqual(lang, "en")
        self.assertIsInstance(result, dict)

    def test_lint_text_russian(self):
        """Test lint_text with Russian text."""
        text = "# Тест\n\nЭто русский текст."
        lang, result = common.lint_text(text)

        self.assertEqual(lang, "ru")
        self.assertIsInstance(result, dict)

    def test_lint_text_spanish_explicit_lang(self):
        """es routes to the Spanish linter when asked explicitly (#252)."""
        text = "El servidor inicia el servicio tras el reinicio.\n"
        lang, result = common.lint_text(text, lang="es")

        self.assertEqual(lang, "es")
        self.assertIn("total_per100w", result)


class TestEmit(unittest.TestCase):
    """Tests for emit function."""

    def test_emit_simple_dict(self):
        """Test emit with simple dictionary."""
        obj = {"key": "value", "number": 42}
        out = emit_out(common.emit, obj)
        parsed = json.loads(out)

        self.assertEqual(parsed["key"], "value")
        self.assertEqual(parsed["number"], 42)

    def test_emit_unicode(self):
        """Test emit with unicode characters."""
        obj = {"text": "Русский текст"}
        out = emit_out(common.emit, obj)
        parsed = json.loads(out)

        self.assertEqual(parsed["text"], "Русский текст")

    def test_emit_nested_dict(self):
        """Test emit with nested dictionary."""
        obj = {"level1": {"level2": {"value": 123}}}
        out = emit_out(common.emit, obj)
        parsed = json.loads(out)

        self.assertEqual(parsed["level1"]["level2"]["value"], 123)


class TestRunLinter(unittest.TestCase):
    """Tests for run_linter function."""

    def test_run_linter_invalid_lang(self):
        """Test run_linter with invalid language."""
        with tempfile.TemporaryDirectory() as tmp:
            test_file = Path(tmp) / "test.md"
            test_file.write_text("# Test")

            with self.assertRaisesRegex(ValueError, "unknown language"):
                common.run_linter("invalid", str(test_file))

    def test_run_linter_spanish(self):
        """es is registered and its linter answers --json (#252)."""
        with tempfile.TemporaryDirectory() as tmp:
            test_file = Path(tmp) / "test.md"
            test_file.write_text("El servidor inicia el servicio.\n", encoding="utf-8")

            result = common.run_linter("es", str(test_file))

            self.assertIn("total_per100w", result)

    def test_run_linter_german_and_french(self):
        """de and fr are registered and their linters answer --json (#265)."""
        with tempfile.TemporaryDirectory() as tmp:
            test_file = Path(tmp) / "test.md"
            test_file.write_text("Der Server startet den Dienst.\n", encoding="utf-8")

            for lang in ("de", "fr"):
                result = common.run_linter(lang, str(test_file))
                self.assertIn("total_per100w", result)


class TestWrapperMatchesLinterCli(unittest.TestCase):
    """The wrappers must return exactly what the linter's own --json prints.

    The wrappers load the linters in-process instead of spawning them, so
    nothing else would notice the two paths drifting apart: a renamed key, a
    reordered dict, or a findings row assembled differently all still produce
    a plausible result. Comparing serialised JSON keeps key order inside the
    contract. Both linter interfaces are covered -- en/ru/es build findings
    from diagnostics(), de/fr return them from lint_text() -- and the samples
    are the ones scripts/check.sh already lints, so no fixture is added. The
    baselines carry the violations that make a findings list worth comparing.
    """

    SAMPLES = {
        "en": ("en/samples/ste.md", "en/samples/baseline.md"),
        "ru": ("ru/samples/utr.md", "ru/samples/baseline.md"),
        "es": ("es/samples/skill.md", "es/samples/baseline.md"),
        "de": ("de/samples/ste.md", "de/samples/baseline.md"),
        "fr": ("fr/samples/ste.md", "fr/samples/baseline.md"),
    }

    def cli_payload(self, lang, path):
        """Run the linter the way the wrappers used to; take its one value."""
        proc = subprocess.run(
            [sys.executable, str(common.LINTERS[lang]), "--json", str(path)],
            capture_output=True,
            text=True,
            cwd=str(common.KIT_ROOT),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return next(iter(json.loads(proc.stdout).values()))

    @staticmethod
    def dumped(obj):
        """Serialise so that key order is part of the comparison."""
        return json.dumps(obj, ensure_ascii=False)

    def test_run_linter_matches_cli_for_every_language(self):
        for lang, rels in self.SAMPLES.items():
            for rel in rels:
                with self.subTest(lang=lang, sample=rel):
                    path = common.KIT_ROOT / rel
                    self.assertEqual(
                        self.dumped(common.run_linter(lang, str(path))),
                        self.dumped(self.cli_payload(lang, path)),
                    )

    def test_lint_text_matches_cli_without_writing_a_file(self):
        for lang, rels in self.SAMPLES.items():
            for rel in rels:
                with self.subTest(lang=lang, sample=rel):
                    path = common.KIT_ROOT / rel
                    text = path.read_text(encoding="utf-8")
                    expected = self.cli_payload(lang, path)

                    got_lang, result = common.lint_text(text, lang)
                    self.assertEqual(got_lang, lang)

                    if "path" in expected:
                        # de/fr report the file they were handed. The wrappers
                        # key results by their own input path and slim "path"
                        # out, so a string lint reports the placeholder.
                        self.assertEqual(result["path"], "<text>")
                        expected = {k: v for k, v in expected.items() if k != "path"}
                        result = {k: v for k, v in result.items() if k != "path"}

                    self.assertEqual(self.dumped(result), self.dumped(expected))


if __name__ == "__main__":
    unittest.main()
