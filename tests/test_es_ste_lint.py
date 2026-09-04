#!/usr/bin/env python3
"""Tests for the Spanish linter (es-ste-lint.py).

Written in unittest form so scripts/check.sh collects it; covers the
technical-register allowlist from issue #253 at rule level.
"""

import contextlib
import importlib.util
import io
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load(relpath, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / relpath)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# The file name carries a dash, so a plain import cannot reach it.
es_ste_lint = load("es/es-ste-lint.py", "es_ste_lint")


class WithTmpDir(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp_path = pathlib.Path(self._tmp.name)

    def write(self, name, text):
        path = self.tmp_path / name
        path.write_text(text, encoding="utf-8")
        return str(path)


class TestEsLintBasic(WithTmpDir):
    """Basic functionality of the Spanish linter."""

    def test_lint_returns_expected_structure(self):
        result = es_ste_lint.lint("El servidor reinicia el servicio.")
        for key in ("words", "violations", "total", "total_per100w", "longest_sentence"):
            self.assertIn(key, result)

    def test_clean_spanish_text_scores_zero(self):
        result = es_ste_lint.lint("El servidor inicia el servicio tras el reinicio.\n")
        self.assertEqual(result["total"], 0)

    def test_empty_text_scores_zero(self):
        result = es_ste_lint.lint("")
        self.assertEqual(result["total"], 0)


class TestEsPatterns(unittest.TestCase):
    """Each slop category fires on its pattern."""

    def test_clerical(self):
        r = es_ste_lint.lint("A efectos de la revisión, abra el archivo.")
        self.assertGreaterEqual(r["violations"]["clerical_phrase"], 1)

    def test_marketing(self):
        r = es_ste_lint.lint("Esta solución innovadora y revolucionaria es robusta.")
        self.assertGreaterEqual(r["violations"]["marketing_language"], 2)

    def test_ai_slop(self):
        r = es_ste_lint.lint("En el mundo de hoy, el caché importa.")
        self.assertGreaterEqual(r["violations"]["ai_slop"], 1)

    def test_hedge(self):
        r = es_ste_lint.lint("Básicamente el servidor funciona.")
        self.assertGreaterEqual(r["violations"]["hedge_word"], 1)


class TestTechnicalRegister(unittest.TestCase):
    """The nominalization rule must not fire on standard doc vocabulary (#253).

    Mirrors the ru allowlist from issue #33: nouns like configuración or
    instalación are correct in documentation, not slop.
    """

    def test_technical_cion_words_do_not_fire(self):
        text = (
            "La configuración del sistema. La instalación del paquete. "
            "Inicia sesión. Verifica la conexión. La documentación del "
            "sistema de gestión. El funcionamiento es estable.\n"
        )
        self.assertEqual(es_ste_lint.lint(text)["violations"]["nominalization"], 0)

    def test_real_nominalizations_still_fire(self):
        text = "La utilización de la realización del proceso.\n"
        self.assertGreaterEqual(es_ste_lint.lint(text)["violations"]["nominalization"], 2)

    def test_the_clean_sample_carries_no_nominalization(self):
        text = (ROOT / "es/samples/skill.md").read_text(encoding="utf-8")
        self.assertEqual(es_ste_lint.lint(text)["violations"]["nominalization"], 0)

    def test_the_clean_sample_passes_the_gate(self):
        text = (ROOT / "es/samples/skill.md").read_text(encoding="utf-8")
        self.assertLessEqual(es_ste_lint.lint(text)["total_per100w"], 2)


class TestJsonOutput(WithTmpDir):
    """--json emits one parseable object keyed by path (#252)."""

    def test_json_output_parseable_and_keyed_by_path(self):
        path = self.write("clean.md", "El servidor inicia el servicio.\n")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = es_ste_lint.main(["--json", path])
        self.assertEqual(code, 0)
        payload = json.loads(buf.getvalue())
        self.assertEqual(list(payload), [path])
        self.assertIn("violations", payload[path])
        self.assertIn("total_per100w", payload[path])

    def test_json_with_max_gate_still_fails_above(self):
        path = self.write("slop.md", "Esta solución innovadora y revolucionaria es muy robusta.\n")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = es_ste_lint.main(["--json", "--max", "0", path])
        self.assertEqual(code, 1)
        json.loads(buf.getvalue())  # the output stays parseable

    def test_default_text_line_unchanged(self):
        path = self.write("clean.md", "El servidor inicia el servicio.\n")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = es_ste_lint.main([path])
        self.assertEqual(code, 0)
        out = buf.getvalue()
        self.assertIn("words=", out)
        self.assertIn("per100w=", out)
        self.assertNotIn("{", out)  # the default lane carries no JSON


class TestEsParity(WithTmpDir):
    """Feature parity with en/ru: stats fields, --breakdown, --only,
    --explain, and the stdin mode (#271)."""

    def test_result_carries_en_shaped_fields(self):
        r = es_ste_lint.lint("Esta solución innovadora es básicamente perfecta.\n")
        for key in (
            "sentences",
            "longest_sentence_words",
            "slop",
            "cl",
            "slop_per100w",
            "cl_per100w",
            "per100w",
        ):
            self.assertIn(key, r)
        self.assertEqual(r["slop"] + r["cl"], r["total"])
        self.assertGreater(r["slop"], 0)

    def test_slop_split_counts_the_phrase_categories(self):
        r = es_ste_lint.lint("En el mundo de hoy esta solución innovadora.\n")
        v = r["violations"]
        self.assertEqual(
            r["slop"],
            v["clerical_phrase"] + v["marketing_language"] + v["ai_slop"] + v["hedge_word"],
        )

    def test_breakdown_line_carries_components(self):
        path = self.write("s.md", "En el mundo de hoy la configuración funciona.\n")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = es_ste_lint.main(["--breakdown", path])
        self.assertEqual(code, 0)
        self.assertIn("slop=", buf.getvalue())
        self.assertIn("cl=", buf.getvalue())

    def test_only_slop_gates_on_the_slop_component(self):
        path = self.write("s.md", "En el mundo de hoy la configuración del servidor es estable.\n")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(es_ste_lint.main(["--only", "cl", "--max", "0", path]), 0)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(es_ste_lint.main(["--only", "slop", "--max", "0", path]), 1)

    def test_explain_prints_per_line_findings(self):
        path = self.write("s.md", "En el mundo de hoy el caché importa.\n")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = es_ste_lint.main(["--explain", path])
        self.assertEqual(code, 0)
        self.assertIn("ai_slop", buf.getvalue())
        self.assertIn("L1", buf.getvalue())

    def test_stdin_mode_returns_json(self):
        old = sys.stdin
        sys.stdin = io.StringIO("El servidor inicia el servicio.\n")
        try:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = es_ste_lint.main([])
        finally:
            sys.stdin = old
        self.assertEqual(code, 0)
        payload = json.loads(buf.getvalue())
        self.assertEqual(list(payload), ["<stdin>"])
        self.assertIn("total_per100w", payload["<stdin>"])


ES_CLEAN_SAMPLE = ROOT / "es" / "samples" / "skill.md"
ES_SLOP = "Esta solución innovadora y revolucionaria es robusta."


class TestSpanishCLI(WithTmpDir):
    """The --only/--breakdown/--max surface of main() (phase-1 W1.3)."""

    def write_slop(self):
        path = self.tmp_path / "slop.md"
        path.write_text(ES_SLOP, encoding="utf-8")
        return str(path)

    def test_clean_sample_returns_zero(self):
        self.assertEqual(es_ste_lint.main([str(ES_CLEAN_SAMPLE)]), 0)

    def test_max_threshold_exceeded_returns_one(self):
        self.assertEqual(es_ste_lint.main(["--max", "0", self.write_slop()]), 1)

    def test_max_equals_form_is_accepted(self):
        self.assertEqual(es_ste_lint.main(["--max=100", self.write_slop()]), 0)

    def test_only_slop_component_is_accepted(self):
        self.assertEqual(es_ste_lint.main(["--only", "slop", "--max=100", self.write_slop()]), 0)

    def test_only_without_value_returns_two(self):
        self.assertEqual(es_ste_lint.main(["--only"]), 2)

    def test_only_with_bad_value_returns_two(self):
        self.assertEqual(es_ste_lint.main(["--only", "nope", "x.md"]), 2)

    def test_only_with_bad_equals_value_returns_two(self):
        self.assertEqual(es_ste_lint.main(["--only=nope", "x.md"]), 2)

    def test_max_without_number_returns_two(self):
        self.assertEqual(es_ste_lint.main(["--max"]), 2)

    def test_max_with_non_numeric_returns_two(self):
        self.assertEqual(es_ste_lint.main(["--max", "abc", "x.md"]), 2)

    def test_max_with_non_numeric_equals_form_returns_two(self):
        self.assertEqual(es_ste_lint.main(["--max=abc", "x.md"]), 2)

    def test_help_returns_zero_and_prints_usage(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = es_ste_lint.main(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("--only", buf.getvalue())

    def test_unknown_option_returns_two(self):
        self.assertEqual(es_ste_lint.main(["--nope", "x.md"]), 2)

    def test_json_output_contains_file_and_findings(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = es_ste_lint.main(["--json", self.write_slop()])
        out = buf.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("slop.md", out)
        self.assertIn('"findings"', out)

    def test_explain_prints_line_numbers(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = es_ste_lint.main(["--explain", self.write_slop()])
        self.assertEqual(code, 0)
        self.assertIn("L1", buf.getvalue())

    def test_breakdown_prints_component_counts(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = es_ste_lint.main(["--breakdown", self.write_slop()])
        self.assertEqual(code, 0)
        self.assertIn("slop=", buf.getvalue())

    def test_no_arguments_reads_stdin(self):
        from unittest import mock

        buf = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO(ES_CLEAN_SAMPLE.read_text(encoding="utf-8"))):
            with contextlib.redirect_stdout(buf):
                code = es_ste_lint.main([])
        self.assertEqual(code, 0)
        self.assertIn('"<stdin>"', buf.getvalue())

    def test_unreadable_input_returns_two(self):
        self.assertEqual(es_ste_lint.main(["/nonexistent/file.md"]), 2)


if __name__ == "__main__":
    unittest.main()
