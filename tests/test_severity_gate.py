"""Severity tiers and the second, orthogonal gate.

`--max` is a rate: violations per 100 words. A rate cannot express "this
one finding is disqualifying", so a long document carrying a single
unsourced marketing claim passed the gate on volume alone. Every finding
now carries a tier, and `--max-severity TOLERATED` fails the run on any
finding strictly above it, independently of the rate.

The scale is three tiers - note, minor, major - and only two categories
reach major in any language: the machine-signature filler (ai_slop) and
the unsourced claim (marketing / marketing_adjective). Both are what
PURPOSE.md calls information loss rather than taste. Everything else is a
register or rhythm rule, which belongs to the rate.

The rate is computed over the whole text and the severity gate over the
findings, so the two gates answer different questions and both are needed.
"""

import contextlib
import importlib.util
import io
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]

LINTERS = {
    "en": ("en/ste-lint.py", "ste_lint_severity_en"),
    "ru": ("ru/ru-ste-lint.py", "ru_ste_lint_severity_ru"),
}


def load(relpath, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / relpath)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_linter(relpath, *args):
    return subprocess.run(
        [sys.executable, str(ROOT / relpath), *args],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    )


def call_return(mod, argv):
    buf, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
        code = mod.main(argv)
    return code, buf.getvalue(), err.getvalue()


TIERS = ("note", "minor", "major")

# One major finding each: ai_slop filler plus an unsourced marketing claim.
# Both strings quote entries the rule lists actually carry: "in today's
# fast-paced world" + "seamless" (en), "в современном мире" + "бесшовное" (ru).
MAJOR = {
    "en": "In today's fast-paced world we deliver seamless solutions.\n",
    "ru": "В современном мире мы предлагаем бесшовное решение.\n",
}
# Register and rhythm findings only: no category above minor.
MINOR_ONLY = {
    "en": "The parser utilizes the cache; it performs validation of the input.\n",
    "ru": "Файл читается парсером.\n",
}


class SeveritySchemaTests(unittest.TestCase):
    """The tier map is complete, shared in vocabulary, and honest about majors."""

    def test_every_category_has_a_severity(self):
        for lang, (relpath, name) in LINTERS.items():
            with self.subTest(lang=lang):
                mod = load(relpath, name)
                missing = set(mod.SUGGEST) - set(mod.SEVERITY)
                self.assertEqual(missing, set(), f"categories without a severity: {missing}")

    def test_vocabulary_is_identical_across_languages(self):
        seen = {}
        for lang, (relpath, name) in LINTERS.items():
            mod = load(relpath, name)
            seen[lang] = (tuple(mod.SEVERITY_ORDER), set(mod.SEVERITY.values()))
        self.assertEqual(seen["en"], seen["ru"])
        self.assertEqual(seen["en"][0], TIERS)
        self.assertTrue(seen["en"][1] <= set(TIERS))

    def test_no_category_is_unassigned(self):
        # a severity lookup must never fall back silently for a known rule
        for lang, (relpath, name) in LINTERS.items():
            with self.subTest(lang=lang):
                mod = load(relpath, name)
                for category in mod.SUGGEST:
                    self.assertIn(mod.SEVERITY[category], TIERS)

    def test_major_is_reserved_for_slop_and_marketing(self):
        expectations = {
            "en": {"ai_slop", "marketing_adjective"},
            "ru": {"ai_slop", "marketing"},
        }
        for lang, (relpath, name) in LINTERS.items():
            with self.subTest(lang=lang):
                mod = load(relpath, name)
                majors = {cat for cat, tier in mod.SEVERITY.items() if tier == "major"}
                self.assertEqual(majors, expectations[lang])


class SeverityInFindingsTests(unittest.TestCase):
    """Findings carry the tier, in the linter JSON and through the wrapper."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def write(self, name, text):
        path = pathlib.Path(self.tmp.name) / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    def test_json_findings_carry_severity(self):
        for lang, (relpath, _name) in LINTERS.items():
            with self.subTest(lang=lang):
                path = self.write(f"slop-{lang}.md", MAJOR[lang])
                proc = run_linter(relpath, "--json", path)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                payload = json.loads(proc.stdout)
                findings = list(payload.values())[0]["findings"]
                self.assertTrue(findings)
                for finding in findings:
                    self.assertIn(finding["severity"], TIERS)

    def test_severity_matches_the_rule_tier(self):
        for lang, (relpath, name) in LINTERS.items():
            with self.subTest(lang=lang):
                mod = load(relpath, name)
                path = self.write(f"slop2-{lang}.md", MAJOR[lang])
                proc = run_linter(relpath, "--json", path)
                findings = list(json.loads(proc.stdout).values())[0]["findings"]
                for finding in findings:
                    self.assertEqual(
                        finding["severity"],
                        mod.SEVERITY[finding["rule"]],
                        finding,
                    )

    def test_a_major_finding_is_present_in_the_major_text(self):
        for lang, (relpath, _name) in LINTERS.items():
            with self.subTest(lang=lang):
                path = self.write(f"slop3-{lang}.md", MAJOR[lang])
                proc = run_linter(relpath, "--json", path)
                findings = list(json.loads(proc.stdout).values())[0]["findings"]
                self.assertIn("major", [f["severity"] for f in findings], findings)

    def test_wrapper_emits_the_same_keys_in_the_same_order(self):
        # common._lint_inprocess rebuilds the findings the linter's own
        # --json branch builds; the key order is part of that contract
        from tools.aslint import common

        for lang, (relpath, _name) in LINTERS.items():
            with self.subTest(lang=lang):
                path = self.write(f"slop4-{lang}.md", MAJOR[lang])
                proc = run_linter(relpath, "--json", path)
                own = list(json.loads(proc.stdout).values())[0]["findings"]
                wrapped = common.run_linter(lang, path)["findings"]
                self.assertTrue(own)
                self.assertEqual(
                    [list(f) for f in own],
                    [list(f) for f in wrapped],
                )
                self.assertEqual(own, wrapped)


class SeverityGateTests(unittest.TestCase):
    """--max-severity fails on a finding above the tolerated tier."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def write(self, name, text):
        path = pathlib.Path(self.tmp.name) / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    def test_major_finding_fails_the_severity_gate(self):
        for lang, (relpath, _name) in LINTERS.items():
            with self.subTest(lang=lang):
                path = self.write(f"gate-{lang}.md", MAJOR[lang])
                proc = run_linter(relpath, "--max-severity", "minor", path)
                self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
                self.assertIn("--max-severity", proc.stderr)

    def test_minor_findings_pass_the_same_gate(self):
        for lang, (relpath, _name) in LINTERS.items():
            with self.subTest(lang=lang):
                path = self.write(f"minor-{lang}.md", MINOR_ONLY[lang])
                proc = run_linter(relpath, "--max-severity", "minor", path)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_the_two_gates_are_orthogonal(self):
        # a rate gate cannot see one disqualifying finding in a long text
        for lang, (relpath, _name) in LINTERS.items():
            with self.subTest(lang=lang):
                filler = " ".join(["The server starts the service after a restart."] * 40)
                path = self.write(f"long-{lang}.md", f"{filler}\n\n{MAJOR[lang]}")
                rate_only = run_linter(relpath, "--max", "100", path)
                self.assertEqual(rate_only.returncode, 0, rate_only.stderr)
                both = run_linter(relpath, "--max", "100", "--max-severity", "minor", path)
                self.assertEqual(both.returncode, 1, both.stdout + both.stderr)

    def test_tolerating_major_disables_the_severity_gate(self):
        for lang, (relpath, _name) in LINTERS.items():
            with self.subTest(lang=lang):
                path = self.write(f"tolerate-{lang}.md", MAJOR[lang])
                proc = run_linter(relpath, "--max-severity", "major", path)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_note_tier_fails_on_minor(self):
        for lang, (relpath, _name) in LINTERS.items():
            with self.subTest(lang=lang):
                path = self.write(f"note-{lang}.md", MINOR_ONLY[lang])
                proc = run_linter(relpath, "--max-severity", "note", path)
                self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)

    def test_equals_syntax(self):
        for lang, (relpath, _name) in LINTERS.items():
            with self.subTest(lang=lang):
                path = self.write(f"eq-{lang}.md", MAJOR[lang])
                proc = run_linter(relpath, "--max-severity=minor", path)
                self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)

    def test_unknown_tier_is_a_usage_error(self):
        for lang, (relpath, name) in LINTERS.items():
            with self.subTest(lang=lang):
                mod = load(relpath, name)
                code, _, err = call_return(mod, ["--max-severity", "blocker", "x.md"])
                self.assertEqual(code, 2)
                self.assertIn("--max-severity", err)

    def test_missing_value_is_a_usage_error(self):
        for lang, (relpath, name) in LINTERS.items():
            with self.subTest(lang=lang):
                mod = load(relpath, name)
                code, _, err = call_return(mod, ["--max-severity"])
                self.assertEqual(code, 2)
                self.assertIn("--max-severity", err)

    def test_severity_gate_works_on_stdin(self):
        for lang, (relpath, _name) in LINTERS.items():
            with self.subTest(lang=lang):
                proc = subprocess.run(
                    [sys.executable, str(ROOT / relpath), "--max-severity", "minor"],
                    input=MAJOR[lang],
                    capture_output=True,
                    text=True,
                    cwd=str(ROOT),
                )
                self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)

    def test_rate_gate_still_works_alone(self):
        # adding the severity gate must not change what --max alone does
        for lang, (relpath, _name) in LINTERS.items():
            with self.subTest(lang=lang):
                path = self.write(f"rate-{lang}.md", MAJOR[lang])
                self.assertEqual(run_linter(relpath, "--max", "100", path).returncode, 0)
                self.assertEqual(run_linter(relpath, "--max", "0", path).returncode, 1)


class CleanSampleSeverityTests(unittest.TestCase):
    """The kit's own clean samples must carry nothing above minor."""

    def test_clean_samples_have_no_major_finding(self):
        samples = {
            "en": ("en/ste-lint.py", "en/samples/ste.md"),
            "ru": ("ru/ru-ste-lint.py", "ru/samples/utr.md"),
        }
        for lang, (relpath, sample) in samples.items():
            with self.subTest(lang=lang):
                proc = run_linter(relpath, "--json", sample)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                findings = list(json.loads(proc.stdout).values())[0]["findings"]
                majors = [f for f in findings if f["severity"] == "major"]
                self.assertEqual(majors, [], f"{sample} must stay clear of major findings")

    def test_clean_samples_pass_the_recommended_gate(self):
        samples = {
            "en": ("en/ste-lint.py", "en/samples/ste.md"),
            "ru": ("ru/ru-ste-lint.py", "ru/samples/utr.md"),
        }
        for lang, (relpath, sample) in samples.items():
            with self.subTest(lang=lang):
                proc = run_linter(relpath, "--max", "2", "--max-severity", "minor", sample)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
