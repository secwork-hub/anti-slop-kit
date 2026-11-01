"""Tests for the French linter (fr/fr-ste-lint.py)

Part of the phase-1 coverage push (ultra-plan 2026-09-04, W1.4).
The French linter had library-level tests only via test_linters.py; this
module pins the CLI surface: --max forms, --json, --explain, stdin mode,
exit codes. Ported to unittest so scripts/check.sh collects it (#242).
"""

import contextlib
import importlib.util
import io
import json
import pathlib
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load(relpath, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / relpath)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# The file name carries a dash, so a plain import cannot reach it.
fr_ste_lint = load("fr/fr-ste-lint.py", "fr_ste_lint")


def captured(fn, *args, **kwargs):
    """Run fn(), return (result_or_Exit, stdout_text).

    SystemExit is caught: the return value is the exception's code.
    """
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            result = fn(*args, **kwargs)
        except SystemExit as exc:
            result = exc
    return result, buf.getvalue()


SLOP_FR = (
    "Fondamentalement, ce produit révolutionnaire est très simple. "
    "En fait, il est robuste, intuitif et de pointe."
)
CLEAN_FR = "Le serveur enregistre les données des capteurs à chaque minute."


class WithTmpDir(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp_path = pathlib.Path(self._tmp.name)

    def write(self, name, text):
        path = self.tmp_path / name
        path.write_text(text, encoding="utf-8")
        return path


class TestFrenchLibrary(WithTmpDir):
    def test_lint_file_returns_expected_structure(self):
        result = fr_ste_lint.lint_file(self.write("a.md", CLEAN_FR))
        for key in ("path", "words", "violations", "score", "findings"):
            self.assertIn(key, result)
        self.assertEqual(result["violations"], 0)

    def test_empty_file_scores_zero_without_division_error(self):
        result = fr_ste_lint.lint_file(self.write("empty.md", ""))
        self.assertEqual(result["words"], 0)
        self.assertEqual(result["score"], 0)
        self.assertEqual(result["findings"], [])

    def test_all_three_rule_classes_fire(self):
        result = fr_ste_lint.lint_file(self.write("slop.md", SLOP_FR))
        types = {v["type"] for v in result["findings"]}
        self.assertIn("banned", types)
        self.assertIn("marketing", types)
        self.assertIn("filler", types)
        self.assertGreater(result["score"], 0)

    def test_findings_carry_type_word_and_position(self):
        violations = fr_ste_lint.find_violations("En fait, c'est robuste.")
        self.assertTrue(violations)
        for violation in violations:
            self.assertEqual(sorted(violation), ["position", "type", "word"])

    def test_count_words_is_unicode_aware(self):
        # The apostrophe splits "l'école" into "l" and "école".
        self.assertEqual(fr_ste_lint.count_words("Élève à l'école"), 4)

    def test_matching_is_case_insensitive(self):
        violations = fr_ste_lint.find_violations("BASIQUEMENT")
        self.assertEqual([v["type"] for v in violations], ["banned"])


class TestFrenchCLI(WithTmpDir):
    def test_valid_file_exits_zero_or_one(self):
        result, _ = captured(fr_ste_lint.main, [str(self.write("c.md", CLEAN_FR))])
        self.assertIsInstance(result, SystemExit)
        self.assertEqual(result.code, 0)

    def test_max_threshold_exceeded_exits_one(self):
        result, _ = captured(fr_ste_lint.main, ["--max", "0", str(self.write("s.md", SLOP_FR))])
        self.assertIsInstance(result, SystemExit)
        self.assertEqual(result.code, 1)

    def test_max_equals_form_is_accepted(self):
        result, _ = captured(fr_ste_lint.main, ["--max=100", str(self.write("s.md", SLOP_FR))])
        self.assertIsInstance(result, SystemExit)
        self.assertEqual(result.code, 0)

    def test_max_without_number_exits_two(self):
        result, _ = captured(fr_ste_lint.main, ["--max"])
        self.assertIsInstance(result, SystemExit)
        self.assertEqual(result.code, 2)

    def test_max_with_non_numeric_exits_two(self):
        result, _ = captured(fr_ste_lint.main, ["--max", "abc", "x.md"])
        self.assertIsInstance(result, SystemExit)
        self.assertEqual(result.code, 2)

    def test_max_with_non_numeric_equals_form_exits_two(self):
        result, _ = captured(fr_ste_lint.main, ["--max=abc", "x.md"])
        self.assertIsInstance(result, SystemExit)
        self.assertEqual(result.code, 2)

    def test_unknown_option_exits_two(self):
        result, _ = captured(fr_ste_lint.main, ["--nope", "x.md"])
        self.assertIsInstance(result, SystemExit)
        self.assertEqual(result.code, 2)

    def test_json_output_contains_file_key(self):
        # Decode the payload instead of grepping the raw text: Windows paths reach the
        # output with escaped backslashes, so a substring check on the raw JSON was red
        # for a correct answer (measured 2026-11-02).
        path = self.write("j.md", CLEAN_FR)
        result, out = captured(fr_ste_lint.main, ["--json", str(path)])
        self.assertIsInstance(result, SystemExit)
        payload = json.loads(out)
        self.assertIn(str(path), payload)
        self.assertIn("words", payload[str(path)])

    def test_explain_lists_findings(self):
        path = self.write("e.md", SLOP_FR)
        result, out = captured(fr_ste_lint.main, ["--explain", str(path)])
        self.assertIsInstance(result, SystemExit)
        self.assertIn("- marketing:", out)

    def test_no_arguments_reads_stdin(self):
        with mock.patch("sys.stdin", io.StringIO(CLEAN_FR)):
            result, out = captured(fr_ste_lint.main, [])
        self.assertIsInstance(result, SystemExit)
        self.assertEqual(result.code, 0)
        self.assertIn('"<stdin>"', out)

    def test_stdin_with_max_exceeded_exits_one(self):
        with mock.patch("sys.stdin", io.StringIO(SLOP_FR)):
            result, _ = captured(fr_ste_lint.main, ["--max", "0"])
        self.assertIsInstance(result, SystemExit)
        self.assertEqual(result.code, 1)

    def test_unreadable_input_exits_two(self):
        # The tmp dir itself globs to one "file" that cannot be opened.
        result, _ = captured(fr_ste_lint.main, [str(self.tmp_path)])
        self.assertIsInstance(result, SystemExit)
        self.assertEqual(result.code, 2)

    def test_multiple_files_are_all_reported(self):
        first = self.write("one.md", CLEAN_FR)
        second = self.write("two.md", SLOP_FR)
        result, out = captured(fr_ste_lint.main, ["--json", str(first), str(second)])
        self.assertIsInstance(result, SystemExit)
        payload = json.loads(out)
        self.assertEqual(sorted(payload), sorted([str(first), str(second)]))


if __name__ == "__main__":
    unittest.main()
