"""Tests for the Kobak excess-vocabulary layer in en/ste-lint.py.

W2.1 of the 2026-09 plan: the lexicon is embedded in the linter between
generated markers, reproducible from the source CSV via
scripts/import_kobak_lexicon.py, and reported only under --excess so the
default output format and the clean-sample gate stay frozen.
"""

import importlib.util
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load(name, relpath):
    spec = importlib.util.spec_from_file_location(name, ROOT / relpath)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


en = load("en_ste_lint_excess", "en/ste-lint.py")
gen = load("import_kobak_lexicon", "scripts/import_kobak_lexicon.py")


class TestEmbeddedLexicon(unittest.TestCase):
    """The block inside en/ste-lint.py is well-formed and consistent."""

    def test_tiers_sorted_unique_lowercase(self):
        for tier in (en.EXCESS_TIER1, en.EXCESS_TIER2):
            self.assertTrue(tier)
            self.assertEqual(tier, sorted(tier))
            self.assertEqual(len(tier), len(set(tier)))
            for word in tier:
                self.assertEqual(word, word.lower())

    def test_tiers_disjoint_and_nonempty_words(self):
        self.assertFalse(set(en.EXCESS_TIER1) & set(en.EXCESS_TIER2))
        for word in en.EXCESS_TIER1 + en.EXCESS_TIER2:
            self.assertRegex(word, r"^[a-z][a-z-]*$")

    def test_tier1_covers_focal_markers(self):
        for word in ("delve", "intricate", "pivotal", "underscore", "showcasing"):
            self.assertIn(word, en.EXCESS_TIER1)

    def test_tier1_excludes_nonfocal_style_words(self):
        # common words tagged style in the study, but not focal markers;
        # "this" is a real excess-vocab style word, not a typo
        for word in ("additionally", "across", "this"):
            self.assertNotIn(word, en.EXCESS_TIER1)
            self.assertIn(word, en.EXCESS_TIER2)

    def test_source_is_documented(self):
        self.assertIn("Kobak", en.EXCESS_VOCAB_SOURCE)
        self.assertIn("MIT", en.EXCESS_VOCAB_SOURCE)
        self.assertIn("53db991", en.EXCESS_VOCAB_SOURCE)

    def test_tier_regexes_word_boundaries(self):
        self.assertEqual(
            en.EXCESS_TIER1_RE.findall("Delve realm Delving"), ["Delve", "realm", "Delving"]
        )
        # case-insensitive, and tier words never leak into the other regex
        self.assertEqual(en.EXCESS_TIER2_RE.findall("underscored DELVES"), [])


class TestExcessVocabulary(unittest.TestCase):
    TEXT = (
        "This report delves into the data and showcases the results. "
        "Additionally, the team surpassed every target."
    )

    def test_default_lint_has_no_excess_key(self):
        result = en.lint(self.TEXT)
        self.assertNotIn("excess_vocab", result)
        # the default result keys are frozen by rule 5
        for key in ("words", "total", "per100w", "slop", "cl"):
            self.assertIn(key, result)

    def test_excess_counts_and_samples(self):
        result = en.lint(self.TEXT, excess=True)
        ev = result["excess_vocab"]
        self.assertEqual(ev["tier1"], 3)  # delves, showcases, surpassed
        self.assertEqual(ev["tier2"], 3)  # this, into, additionally
        self.assertEqual(ev["sample_tier1"], ["delves", "showcases", "surpassed"])
        self.assertEqual(ev["sample_tier2"], ["this", "into", "additionally"])
        self.assertGreater(ev["tier1_per100w"], 0.0)

    def test_excess_never_changes_total(self):
        plain = en.lint(self.TEXT)
        with_excess = en.lint(self.TEXT, excess=True)
        self.assertEqual(plain["total"], with_excess["total"])
        self.assertEqual(plain["per100w"], with_excess["per100w"])

    def test_clean_text_zero_counts(self):
        ev = en.excess_vocabulary("A plain sentence about ducks and weather.")
        self.assertEqual(ev["tier1"], 0)
        self.assertEqual(ev["tier2"], 0)
        self.assertEqual(ev["sample_tier1"], [])


class TestCLI(unittest.TestCase):
    def _run(self, *args, text=None):
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as fh:
            fh.write(text or "This report delves into the data.\n")
            path = fh.name
        proc = subprocess.run(
            [sys.executable, str(ROOT / "en" / "ste-lint.py"), *args, path],
            capture_output=True,
            text=True,
        )
        pathlib.Path(path).unlink()
        return proc

    def test_flag_adds_key_without_changing_exit_code(self):
        text = "This report delves into the data. It showcases the realm.\n"
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as fh:
            fh.write(text)
            path = fh.name
        try:
            plain = subprocess.run(
                [sys.executable, str(ROOT / "en" / "ste-lint.py"), "--json", path],
                capture_output=True,
                text=True,
            )
            with_flag = subprocess.run(
                [sys.executable, str(ROOT / "en" / "ste-lint.py"), "--json", "--excess", path],
                capture_output=True,
                text=True,
            )
        finally:
            pathlib.Path(path).unlink()
        self.assertEqual(plain.returncode, with_flag.returncode)
        base = json.loads(plain.stdout)
        extra = json.loads(with_flag.stdout)
        key = next(iter(base))
        self.assertNotIn("excess_vocab", base[key])
        self.assertIn("excess_vocab", extra[key])
        self.assertEqual(base[key]["total"], extra[key]["total"])
        self.assertEqual(extra[key]["excess_vocab"]["tier1"], 3)
        self.assertEqual(extra[key]["excess_vocab"]["tier2"], 2)  # "This", "into"

    def test_text_output_shows_excess_counts(self):
        proc = self._run("--excess", text="This report delves into the data.\n")
        self.assertIn("excess_t1=", proc.stdout)
        self.assertIn("excess_t2=", proc.stdout)

    def test_clean_sample_gate_unchanged(self):
        # documented numbers must not drift: the gate runs without --excess
        proc = subprocess.run(
            [
                sys.executable,
                str(ROOT / "en" / "ste-lint.py"),
                "--max",
                "2",
                str(ROOT / "en" / "samples" / "ste.md"),
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


class TestGenerator(unittest.TestCase):
    SYNTHETIC_CSV = (
        'index,"word","type","part_of_speech","comment"\n'
        '1,"delve","style","verb","focal"\n'
        '2,"delves","style","verb","focal inflection"\n'
        '3,"across","style","prep","plain"\n'
        '4,"apoptosis","content","noun","biomedical"\n'
        '5,"intricate","style","adj","focal"\n'
    )

    def _tmp_csv(self):
        fh = tempfile.NamedTemporaryFile(
            "w", suffix=".csv", delete=False, encoding="utf-8", newline=""
        )
        fh.write(self.SYNTHETIC_CSV)
        fh.close()
        return fh.name

    def test_load_splits_tiers_and_drops_content(self):
        path = self._tmp_csv()
        try:
            tier1, tier2 = gen.load_excess_words(path)
        finally:
            pathlib.Path(path).unlink()
        self.assertEqual(tier1, ["delve", "delves", "intricate"])
        self.assertEqual(tier2, ["across"])

    def test_render_block_is_deterministic_and_marked(self):
        tier1, tier2 = ["delve"], ["across"]
        first = gen.render_block(tier1, tier2)
        second = gen.render_block(list(tier1), list(tier2))
        self.assertEqual(first, second)
        self.assertTrue(first.startswith(gen.BEGIN))
        self.assertTrue(first.rstrip("\n").endswith(gen.END))
        self.assertIn('"delve",', first)
        self.assertIn('"across",', first)

    def test_check_detects_drift(self):
        # the real embedded block cannot match a synthetic two-word CSV
        path = self._tmp_csv()
        try:
            self.assertEqual(gen.main(["--csv", path, "--check"]), 1)
            self.assertEqual(gen.main(["--csv", path]), 0)  # print mode
        finally:
            pathlib.Path(path).unlink()

    def test_real_block_matches_source_csv_when_present(self):
        # /tmp is not part of the repo: run only when the operator kept
        # the downloaded CSV around, otherwise this is a no-op skip
        csv_path = pathlib.Path("/tmp/excess_words.csv")
        if not csv_path.exists():
            self.skipTest("source CSV not downloaded in this environment")
        self.assertEqual(gen.main(["--csv", str(csv_path), "--check"]), 0)


if __name__ == "__main__":
    unittest.main()
