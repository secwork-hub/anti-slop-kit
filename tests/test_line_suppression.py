"""Per-line suppression: <!-- anti-slop: ignore RULE[,RULE] -->.

The kit already excludes a whole region between `anti-slop: off` and
`anti-slop: on`. That is the right tool for a generated or quoted block and
the wrong tool for one false positive in a sentence you must keep: wrapping
a single line in region markers hides every other finding on it too, and
nothing records which rule was overruled.

An inline comment now names the rules it overrules, on that line only. `all`
overrules everything on the line. Matching is case-insensitive, an unknown
name matches nothing, and the comment is removed before the line is scanned
so its own words cannot become findings.

Scope boundary, pinned by test_the_rate_is_untouched: the per-100-word score
is computed over the preprocessed text and does not move. Suppression steers
the findings, and therefore the --max-severity veto that reads them, not the
rate. A team gating on --max alone is gating on volume.
"""

import importlib.util
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]

LINTERS = {
    "en": ("en/ste-lint.py", "ste_lint_suppress_en"),
    "ru": ("ru/ru-ste-lint.py", "ru_ste_lint_suppress_ru"),
}


def load(relpath, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / relpath)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_linter(relpath, *args, stdin_text=None):
    return subprocess.run(
        [sys.executable, str(ROOT / relpath), *args],
        input=stdin_text,
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    )


def sarif_of(stdout):
    """The SARIF document from a --format sarif run, which prints a summary first."""
    return json.loads(stdout[stdout.index("{") :])


EN_LINE = "The parser utilizes the cache; it works.\n"
EN_IGNORED = "The parser utilizes the cache; it works. <!-- anti-slop: ignore banned_word -->\n"
RU_LINE = "Файл читается парсером.\n"
RU_IGNORED = "Файл читается парсером. <!-- anti-slop: ignore passive_reflexive -->\n"
EN_MAJOR = "In today's fast-paced world we deliver seamless solutions.\n"
EN_MAJOR_IGNORED = (
    "In today's fast-paced world we deliver seamless solutions. "
    "<!-- anti-slop: ignore ai_slop, marketing_adjective -->\n"
)


class EnSuppressionTests(unittest.TestCase):
    def setUp(self):
        self.en = load(*LINTERS["en"])

    def rules(self, text):
        return [row[1] for row in self.en.diagnostics(text)]

    def test_the_named_rule_is_suppressed(self):
        self.assertNotIn("banned_word", self.rules(EN_IGNORED))

    def test_other_rules_on_the_same_line_survive(self):
        self.assertIn("semicolon", self.rules(EN_IGNORED))

    def test_unsuppressed_line_still_reports(self):
        self.assertIn("banned_word", self.rules(EN_LINE))

    def test_all_suppresses_every_finding_on_the_line(self):
        text = "The parser utilizes the cache; it works. <!-- anti-slop: ignore all -->\n"
        self.assertEqual(self.en.diagnostics(text), [])

    def test_matching_is_case_insensitive(self):
        text = "The parser utilizes the cache. <!-- anti-slop: IGNORE Banned_Word -->\n"
        self.assertNotIn("banned_word", self.rules(text))

    def test_several_rules_in_one_comment(self):
        text = (
            "The parser utilizes the cache; it works. "
            "<!-- anti-slop: ignore banned_word, semicolon -->\n"
        )
        self.assertEqual(self.en.diagnostics(text), [])

    def test_an_unknown_rule_suppresses_nothing(self):
        text = "The parser utilizes the cache. <!-- anti-slop: ignore nonsense_rule -->\n"
        self.assertIn("banned_word", self.rules(text))

    def test_suppression_is_line_scoped(self):
        text = (
            "The parser utilizes the cache. <!-- anti-slop: ignore banned_word -->\n"
            "The writer utilizes the file.\n"
        )
        lines = [row[0] for row in self.en.diagnostics(text) if row[1] == "banned_word"]
        self.assertEqual(lines, [2])

    def test_region_markers_still_work(self):
        text = (
            "<!-- anti-slop: off -->\n"
            "The parser utilizes the cache.\n"
            "<!-- anti-slop: on -->\n"
        )
        self.assertEqual(self.en.diagnostics(text), [])

    def test_a_long_paragraph_is_suppressed_from_its_first_line(self):
        sentence = "The server starts the service after a restart. "
        line = (sentence * 2).strip()
        # four lines of two sentences: one paragraph of eight, over the limit
        plain = "\n".join([line] * 4) + "\n"
        suppressed = "\n".join(
            [line + " <!-- anti-slop: ignore long_paragraph(>6s) -->"] + [line] * 3
        ) + "\n"
        self.assertIn("long_paragraph(>6s)", self.rules(plain))
        self.assertNotIn("long_paragraph(>6s)", self.rules(suppressed))


class RuSuppressionTests(unittest.TestCase):
    def setUp(self):
        self.ru = load(*LINTERS["ru"])

    def rules(self, text):
        return [row[1] for row in self.ru.diagnostics(text)]

    def test_the_named_rule_is_suppressed(self):
        self.assertNotIn("passive_reflexive", self.rules(RU_IGNORED))

    def test_unsuppressed_line_still_reports(self):
        self.assertIn("passive_reflexive", self.rules(RU_LINE))

    def test_all_suppresses_every_finding_on_the_line(self):
        text = "Файл читается парсером. <!-- anti-slop: ignore all -->\n"
        self.assertEqual(self.ru.diagnostics(text), [])

    def test_a_comment_cannot_create_its_own_finding(self):
        # the Russian lists are Cyrillic, so this guards the mechanism rather
        # than one word: the comment text is gone before the line is scanned
        for _line, _rule, match, _sug in self.ru.diagnostics(RU_IGNORED):
            self.assertNotIn("anti-slop", match)


class SuppressionAcrossFormatsTests(unittest.TestCase):
    """Every output reads diagnostics, so every output honours the comment."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def write(self, name, text):
        path = pathlib.Path(self.tmp.name) / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    def test_json_findings_drop_the_suppressed_rule(self):
        path = self.write("en.md", EN_IGNORED)
        proc = run_linter("en/ste-lint.py", "--json", path)
        found = list(json.loads(proc.stdout).values())[0]["findings"]
        self.assertNotIn("banned_word", [f["rule"] for f in found])
        self.assertIn("semicolon", [f["rule"] for f in found])

    def test_explain_drops_the_suppressed_rule(self):
        path = self.write("en2.md", EN_IGNORED)
        proc = run_linter("en/ste-lint.py", "--explain", path)
        self.assertNotIn("banned_word", proc.stdout)
        self.assertIn("semicolon", proc.stdout)

    def test_github_annotations_drop_the_suppressed_rule(self):
        path = self.write("en3.md", EN_IGNORED)
        proc = run_linter("en/ste-lint.py", "--format", "github", path)
        self.assertNotIn("title=banned_word", proc.stdout)
        self.assertIn("title=semicolon", proc.stdout)

    def test_sarif_drops_the_suppressed_rule(self):
        path = self.write("en4.md", EN_IGNORED)
        proc = run_linter("en/ste-lint.py", "--format", "sarif", path)
        results = sarif_of(proc.stdout)["runs"][0]["results"]
        self.assertTrue(results)
        self.assertNotIn("banned_word", [r["ruleId"] for r in results])

    def test_stdin_honours_the_comment_in_the_severity_gate(self):
        # a stdin run prints metrics only, no findings, but the severity veto
        # still reads the text: suppression must reach it there too
        blocked = run_linter(
            "en/ste-lint.py", "--max-severity", "minor", stdin_text=EN_MAJOR
        )
        self.assertEqual(blocked.returncode, 1, blocked.stdout + blocked.stderr)
        cleared = run_linter(
            "en/ste-lint.py", "--max-severity", "minor", stdin_text=EN_MAJOR_IGNORED
        )
        self.assertEqual(cleared.returncode, 0, cleared.stdout + cleared.stderr)

    def test_the_severity_veto_can_be_suppressed(self):
        blocked = run_linter(
            "en/ste-lint.py", "--max-severity", "minor", self.write("en5.md", EN_MAJOR)
        )
        self.assertEqual(blocked.returncode, 1, blocked.stdout + blocked.stderr)
        cleared = run_linter(
            "en/ste-lint.py",
            "--max-severity",
            "minor",
            self.write("en6.md", EN_MAJOR_IGNORED),
        )
        self.assertEqual(cleared.returncode, 0, cleared.stdout + cleared.stderr)


class DocumentedBoundaryTests(unittest.TestCase):
    """The rate is a volume measure over the text; suppression does not move it."""

    def test_the_rate_is_untouched(self):
        en = load(*LINTERS["en"])
        self.assertEqual(en.lint(EN_LINE)["total"], en.lint(EN_IGNORED)["total"])

    def test_the_comment_itself_adds_no_violations(self):
        en = load(*LINTERS["en"])
        plain = en.lint(EN_LINE)
        suppressed = en.lint(EN_IGNORED)
        self.assertEqual(plain["words"], suppressed["words"])


if __name__ == "__main__":
    unittest.main()
