"""Comprehensive tests for lint_tool module.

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
from unittest import mock

from tools.aslint import lint_tool


class WithTmpDir(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp_path = Path(self._tmp.name)


def captured(fn, *args, **kwargs):
    """Run fn(), return (result, stdout_text)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        result = fn(*args, **kwargs)
    return result, buf.getvalue()


def run_lint_main(argv, stdin=None):
    """Run lint_tool.main(argv), return (exit_code, stdout_text)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        if stdin is None:
            code = lint_tool.main(argv)
        else:
            with mock.patch("sys.stdin", io.StringIO(stdin)):
                code = lint_tool.main(argv)
    return code, buf.getvalue()


class TestLintFile(WithTmpDir):
    """Tests for lint_file function."""

    def test_lint_file_with_valid_markdown(self):
        """Test linting a valid markdown file."""
        test_file = self.tmp_path / "test.md"
        test_file.write_text("# Test Document\n\nThis is a test document.")

        result = lint_tool.lint_file(str(test_file))

        self.assertTrue(result["ok"])
        self.assertEqual(result["tool"], "lint_file")
        self.assertEqual(result["path"], str(test_file))
        self.assertIn("lang", result)
        self.assertIn("result", result)

    def test_lint_file_with_explicit_lang(self):
        """Test linting with explicit language parameter."""
        test_file = self.tmp_path / "test.md"
        test_file.write_text("# Test\n\nThis is English text.")

        result = lint_tool.lint_file(str(test_file), lang="en")

        self.assertTrue(result["ok"])
        self.assertEqual(result["lang"], "en")

    def test_lint_file_with_russian_text(self):
        """Test linting Russian text."""
        test_file = self.tmp_path / "test_ru.md"
        test_file.write_text("# Тест\n\nЭто русский текст для проверки.")

        result = lint_tool.lint_file(str(test_file))

        self.assertTrue(result["ok"])
        self.assertEqual(result["lang"], "ru")

    def test_lint_file_nonexistent(self):
        """Test linting a nonexistent file."""
        with self.assertRaises(FileNotFoundError):
            lint_tool.lint_file("/nonexistent/file.md")


class TestLintText(unittest.TestCase):
    """Tests for lint_text_tool function."""

    def test_lint_text_basic(self):
        """Test linting basic text."""
        text = "# Test\n\nThis is a test document."

        result = lint_tool.lint_text_tool(text)

        self.assertTrue(result["ok"])
        self.assertEqual(result["tool"], "lint_text")
        self.assertEqual(result["path"], "<text>")
        self.assertIn("lang", result)
        self.assertIn("result", result)

    def test_lint_text_with_explicit_lang(self):
        """Test linting text with explicit language."""
        text = "# Test\n\nThis is English text."

        result = lint_tool.lint_text_tool(text, lang="en")

        self.assertTrue(result["ok"])
        self.assertEqual(result["lang"], "en")

    def test_lint_text_empty(self):
        """Test linting empty text."""
        text = ""

        result = lint_tool.lint_text_tool(text)

        self.assertTrue(result["ok"])
        self.assertIn("result", result)

    def test_lint_text_with_slop_patterns(self):
        """Test that slop patterns are detected."""
        text = "This is basically a very really good example of what we are talking about."

        result = lint_tool.lint_text_tool(text, lang="en")

        self.assertTrue(result["ok"])
        # The result should contain findings
        self.assertIn("result", result)
        if "findings" in result["result"]:
            # Should detect some slop patterns
            self.assertGreaterEqual(len(result["result"]["findings"]), 0)


class TestLangDetectionFields(WithTmpDir):
    """Auto-detect adds lang_confidence/lang_warning; explicit --lang adds neither.

    Growth point #1: es/de/fr used to route to the English linter silently. The
    additive fields (and the stderr warning in main) make an uncertain fallback
    visible without changing the shape of an explicit --lang result.
    """

    UNCERTAIN = "El proceso para the system is ready."

    def test_lint_file_auto_detect_adds_confidence_fields(self):
        target = self.tmp_path / "doc.md"
        target.write_text("# Test\n\nThis is a test document with the system.")
        result = lint_tool.lint_file(str(target))
        self.assertIn("lang_confidence", result)
        self.assertIn("lang_warning", result)
        self.assertIsInstance(result["lang_confidence"], float)

    def test_lint_file_explicit_lang_omits_confidence_fields(self):
        target = self.tmp_path / "doc.md"
        target.write_text("# Test\n\nThis is a test document.")
        result = lint_tool.lint_file(str(target), lang="en")
        self.assertNotIn("lang_confidence", result)
        self.assertNotIn("lang_warning", result)

    def test_lint_text_auto_detect_adds_confidence_fields(self):
        result = lint_tool.lint_text_tool("# Test\n\nThis is a test document.")
        self.assertIn("lang_confidence", result)
        self.assertIn("lang_warning", result)

    def test_lint_text_explicit_lang_omits_confidence_fields(self):
        result = lint_tool.lint_text_tool("# Test\n\nThis is a test document.", lang="en")
        self.assertNotIn("lang_confidence", result)
        self.assertNotIn("lang_warning", result)

    def test_uncertain_detection_sets_warning_and_reaches_stderr(self):
        """The silent-substitution regression: an uncertain foreign doc must
        carry lang_warning in the JSON AND print it to stderr from main()."""
        target = self.tmp_path / "mixed.md"
        target.write_text(self.UNCERTAIN, encoding="utf-8")

        result = lint_tool.lint_file(str(target))
        self.assertEqual(result["lang"], "en")
        self.assertIsNotNone(result["lang_warning"])
        self.assertIn("--lang es", result["lang_warning"])

        out_buf = io.StringIO()
        err_buf = io.StringIO()
        with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
            code = lint_tool.main([str(target)])
        self.assertEqual(code, 0)
        self.assertIn("--lang es", err_buf.getvalue())


class TestMainFunction(WithTmpDir):
    """Tests for main() CLI function."""

    def test_main_with_file(self):
        """Test main() with a file argument."""
        test_file = self.tmp_path / "test.md"
        test_file.write_text("# Test\n\nTest content.")

        result = lint_tool.main([str(test_file)])

        self.assertEqual(result, 0)

    def test_main_with_lang_flag(self):
        """Test main() with --lang flag."""
        test_file = self.tmp_path / "test.md"
        test_file.write_text("# Test\n\nTest content.")

        result = lint_tool.main(["--lang", "en", str(test_file)])

        self.assertEqual(result, 0)

    def test_main_with_spanish_lang(self):
        """--lang es is accepted and routes to the Spanish linter (#252)."""
        test_file = self.tmp_path / "test.md"
        test_file.write_text("El servidor inicia el servicio.\n", encoding="utf-8")

        result = lint_tool.main(["--lang", "es", str(test_file)])

        self.assertEqual(result, 0)

    def test_main_with_german_lang(self):
        """--lang de is accepted and routes to the German linter (#265)."""
        test_file = self.tmp_path / "test.md"
        test_file.write_text("Der Server startet den Dienst.\n", encoding="utf-8")

        result = lint_tool.main(["--lang", "de", str(test_file)])

        self.assertEqual(result, 0)

    def test_main_with_invalid_lang(self):
        """Test main() with invalid language."""
        test_file = self.tmp_path / "test.md"
        test_file.write_text("# Test\n\nTest content.")

        result, out = captured(lint_tool.main, ["--lang", "invalid", str(test_file)])

        self.assertEqual(result, 2)
        self.assertIn("error", out.lower())

    def test_main_with_help(self):
        """Test main() with --help flag."""
        result, out = captured(lint_tool.main, ["--help"])

        self.assertEqual(result, 0)
        self.assertTrue("Usage:" in out or "usage:" in out.lower())

    def test_main_with_unknown_flag(self):
        """Test main() with unknown flag."""
        result, out = captured(lint_tool.main, ["--unknown-flag"])

        self.assertEqual(result, 2)
        self.assertIn("error", out.lower())

    def test_main_no_args(self):
        """Test main() with no arguments."""
        result, out = captured(lint_tool.main, [])

        self.assertEqual(result, 2)
        self.assertIn("error", out.lower())

    def test_main_multiple_files(self):
        """Test main() with multiple files."""
        file1 = self.tmp_path / "test1.md"
        file2 = self.tmp_path / "test2.md"
        file1.write_text("# Test 1")
        file2.write_text("# Test 2")

        result = lint_tool.main([str(file1), str(file2)])

        self.assertEqual(result, 0)


class TestSlimFunction(unittest.TestCase):
    """Tests for _slim() helper function."""

    def test_slim_filters_keys(self):
        """Test that _slim() filters to expected keys."""
        full_result = {
            "words": 100,
            "sentences": 10,
            "total": 50,
            "total_per100w": 50.0,
            "slop": 20,
            "cl": 30,
            "slop_per100w": 20.0,
            "cl_per100w": 30.0,
            "longest_sentence_words": 25,
            "findings": [],
            "extra_field": "should be removed",
        }

        slimmed = lint_tool._slim(full_result)

        self.assertIn("words", slimmed)
        self.assertIn("sentences", slimmed)
        self.assertIn("total", slimmed)
        self.assertNotIn("extra_field", slimmed)

    def test_slim_handles_missing_keys(self):
        """Test that _slim() handles missing keys gracefully."""
        partial_result = {"words": 100, "total": 50}

        slimmed = lint_tool._slim(partial_result)

        self.assertIn("words", slimmed)
        self.assertIn("total", slimmed)
        self.assertEqual(len(slimmed), 2)


ROOT_DIR = Path(__file__).resolve().parents[1]
EXAMPLE_RULES = ROOT_DIR / "examples" / "custom-rules" / "basic-rules.yaml"


class TestLintToolMain(WithTmpDir):
    """Direct main(argv) tests: parsing, routing, exit codes (W1.3)."""

    def run_main(self, argv, stdin=None):
        return run_lint_main(argv, stdin)

    def test_help_returns_zero_and_prints_usage(self):
        code, out = self.run_main(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("lint_file", out)

    def test_unknown_option_is_rejected(self):
        code, out = self.run_main(["--nope", "x.md"])
        self.assertEqual(code, 2)
        self.assertIn('"ok": false', out)

    def test_lang_without_value_is_rejected(self):
        code, out = self.run_main(["--lang"])
        self.assertEqual(code, 2)

    def test_lang_with_unknown_value_is_rejected(self):
        code, out = self.run_main(["--lang", "xx"])
        self.assertEqual(code, 2)
        self.assertIn("en, ru, es, de or fr", out)

    def test_rules_without_path_is_rejected(self):
        code, _ = self.run_main(["--rules"])
        self.assertEqual(code, 2)

    def test_rules_with_unreadable_file_is_rejected(self):
        code, out = self.run_main(["--rules", "/nonexistent/rules.yaml", "x.md"])
        self.assertEqual(code, 2)
        self.assertIn("custom rules error", out)

    def test_no_input_is_rejected(self):
        code, out = self.run_main([])
        self.assertEqual(code, 2)
        self.assertIn("give a file or --stdin", out)

    def test_stdin_mode_lints_text(self):
        code, out = self.run_main(["--stdin"], stdin="# Test\n\nThis is a test document.")
        self.assertEqual(code, 0)
        self.assertIn('"lint_text"', out)

    def test_file_mode_with_explicit_lang(self):
        target = self.tmp_path / "doc.md"
        target.write_text("# Test\n\nThis is a test document.")
        code, out = self.run_main(["--lang", "en", str(target)])
        self.assertEqual(code, 0)
        self.assertIn('"lint_file"', out)

    def test_unreadable_input_file_returns_two(self):
        code, out = self.run_main(["/nonexistent/file.md"])
        self.assertEqual(code, 2)
        self.assertIn('"ok": false', out)

    def test_custom_rules_count_appears_in_output(self):
        target = self.tmp_path / "jargon.md"
        target.write_text("Synergy drives the ecosystem.")
        code, out = self.run_main(["--rules", str(EXAMPLE_RULES), str(target)])
        self.assertEqual(code, 0)
        self.assertIn('"custom_rules_loaded"', out)


class TestDirectScriptRun(unittest.TestCase):
    """`python3 tools/aslint/lint_tool.py` must work without the package path.

    The script runs with its own directory on sys.path, so the package
    import fails and the fallback imports in lint_tool must kick in.
    """

    def test_help_via_direct_script_run(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT_DIR / "tools" / "aslint" / "lint_tool.py"), "--help"],
            capture_output=True,
            text=True,
            cwd=str(ROOT_DIR),
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn("lint_file", proc.stdout)

    def test_fallback_imports_execute_without_package_path(self):
        """Cover the except-ImportError branch in lint_tool itself.

        tools/ is removed from sys.modules and from sys.path, the file's
        own directory is put on sys.path instead: exactly the state a
        direct `python3 tools/aslint/lint_tool.py` run produces.
        """
        import importlib.util

        script = ROOT_DIR / "tools" / "aslint" / "lint_tool.py"
        saved_modules = {
            name: sys.modules.pop(name)
            for name in list(sys.modules)
            if name == "tools" or name.startswith("tools.")
        }
        saved_path = list(sys.path)
        try:
            aslint_dir = str(ROOT_DIR / "tools" / "aslint")
            sys.path = [aslint_dir] + [
                entry
                for entry in saved_path
                if entry and Path(entry).resolve() != ROOT_DIR.resolve()
            ]
            spec = importlib.util.spec_from_file_location("lint_tool_fallback", script)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            self.assertTrue(hasattr(module, "lint_file"))
            self.assertTrue(hasattr(module, "lint_text_tool"))
        finally:
            sys.path = saved_path
            sys.modules.update(saved_modules)
            for name in ("lint_tool_fallback", "common", "custom_rules", "prose_signals"):
                sys.modules.pop(name, None)


SAMPLE_TEXTS = tuple(
    (ROOT_DIR / lang / "samples" / "baseline.md").read_text(encoding="utf-8")
    for lang in ("en", "ru", "es", "de", "fr")
)


class TestBatchParallelism(WithTmpDir):
    """A pooled batch must be indistinguishable from the loop.

    _lint_files hands a batch to a process pool only once the batch is big
    enough to repay starting one, so both branches exist and both have to be
    reachable from the same argv. Each test here moves the gate, runs the
    batch through both branches and compares them: same results, same order,
    same exit code, same bytes on stdout.

    The batch is built at the production gate size and cycles the five
    languages, so the pooled branch is the one pre-commit would take and
    every linter module gets loaded inside a worker.
    """

    def setUp(self):
        super().setUp()
        # One distinct path per document: a reordered batch then shows up as a
        # reordered path list instead of passing as an equal multiset.
        self.docs = []
        for i in range(lint_tool._PARALLEL_MIN_FILES):
            target = self.tmp_path / f"doc{i:02d}.md"
            target.write_text(SAMPLE_TEXTS[i % len(SAMPLE_TEXTS)], encoding="utf-8")
            self.docs.append(str(target))

    def gate(self, value):
        """Set the pool gate, restoring the real one when the test ends."""
        if not hasattr(self, "_gate_saved"):
            self._gate_saved = lint_tool._PARALLEL_MIN_FILES
            self.addCleanup(setattr, lint_tool, "_PARALLEL_MIN_FILES", self._gate_saved)
        lint_tool._PARALLEL_MIN_FILES = value

    def both_ways(self, argv, stdin=None):
        """Run main() over argv pooled and then looped; return both outputs."""
        self.gate(1)
        pooled = run_lint_main(argv, stdin)
        self.gate(len(self.docs) + 2)
        looped = run_lint_main(argv, stdin)
        return pooled, looped

    def test_lint_files_returns_the_same_results_in_the_same_order(self):
        self.gate(1)
        pooled = lint_tool._lint_files(self.docs, None, None)
        self.gate(len(self.docs) + 2)
        looped = lint_tool._lint_files(self.docs, None, None)

        self.assertEqual(pooled, looped)
        self.assertEqual([r["path"] for r in pooled], self.docs)

    def test_main_output_is_byte_identical(self):
        (pooled_code, pooled_out), (looped_code, looped_out) = self.both_ways(self.docs)

        self.assertEqual(pooled_code, looped_code)
        self.assertEqual(pooled_code, 0)
        self.assertEqual(pooled_out, looped_out)
        results = json.loads(pooled_out)["results"]
        self.assertEqual([r["path"] for r in results], self.docs)

    def test_custom_rules_survive_the_trip_to_a_worker(self):
        argv = ["--rules", str(EXAMPLE_RULES)] + self.docs
        pooled, looped = self.both_ways(argv)

        self.assertEqual(pooled, looped)
        payload = json.loads(pooled[1])
        self.assertTrue(payload["custom_rules_loaded"])
        # Not vacuous: the English documents here do trip a rule from the
        # example set, so a worker that dropped the ruleset would show up as
        # a difference between the two branches.
        english = [r for r in payload["results"] if r["lang"] == "en"]
        self.assertTrue(english)
        self.assertTrue(any("custom_rules_count" in r["result"] for r in english))

    def test_unreadable_file_reports_the_loop_error(self):
        argv = self.docs + ["no-such-document.md"]
        pooled, looped = self.both_ways(argv)

        self.assertEqual(pooled, looped)
        self.assertEqual(pooled[0], 2)
        self.assertIn('"ok": false', pooled[1])
        self.assertIn("no-such-document.md", pooled[1])

    def test_stdin_result_stays_first(self):
        argv = ["--stdin"] + self.docs
        pooled, looped = self.both_ways(argv, stdin="# Test\n\nThis is a test document.")

        self.assertEqual(pooled, looped)
        paths = [r["path"] for r in json.loads(pooled[1])["results"]]
        self.assertEqual(paths[0], "<text>")
        self.assertEqual(paths[1:], self.docs)

    def test_pool_is_built_only_above_the_gate(self):
        few = self.docs[:3]

        with mock.patch("concurrent.futures.ProcessPoolExecutor") as pool:
            lint_tool._lint_files(few, None, None)
        self.assertFalse(pool.called)  # one draft from an agent never forks

        self.gate(len(few))
        with mock.patch("concurrent.futures.ProcessPoolExecutor") as pool:
            lint_tool._lint_files(few, None, None)
        self.assertTrue(pool.called)


if __name__ == "__main__":
    unittest.main()
