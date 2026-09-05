"""Tests for rulepack versioning in the five language linters.

W2.4 of the 2026-09 plan: every linter answers "--version" with its
rulepack identity - id, calendar version, calibration date, and the
model generation the rules were tuned against. The flag is additive:
existing outputs and the clean-sample gates are untouched (rule 5).
"""

import importlib.util
import json
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]

LINTERS = {
    "en": ("en/ste-lint.py", "en-ste"),
    "de": ("de/de-ste-lint.py", "de-ste"),
    "es": ("es/es-ste-lint.py", "es-ste"),
    "fr": ("fr/fr-ste-lint.py", "fr-ste"),
    "ru": ("ru/ru-ste-lint.py", "ru-ste"),
}


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_linter(relpath, *args):
    return subprocess.run(
        [sys.executable, str(ROOT / relpath), *args],
        capture_output=True,
        text=True,
    )


class VersionFlagTests(unittest.TestCase):
    def test_version_text_all_linters(self):
        for lang, (relpath, pid) in LINTERS.items():
            with self.subTest(lang=lang):
                proc = run_linter(relpath, "--version")
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertIn(f"rulepack: {pid} ", proc.stdout)
                self.assertIn("calibrated: ", proc.stdout)
                self.assertIn("target: ", proc.stdout)

    def test_version_json_all_linters(self):
        for lang, (relpath, pid) in LINTERS.items():
            with self.subTest(lang=lang):
                proc = run_linter(relpath, "--version", "--json")
                self.assertEqual(proc.returncode, 0, proc.stderr)
                payload = json.loads(proc.stdout)
                pack = payload["rulepack"]
                self.assertEqual(pack["id"], pid)
                base = {"calibrated", "id", "target", "version"}
                self.assertTrue(base <= set(pack))
                self.assertTrue(set(pack) <= base | {"sources"})

    def test_version_does_not_lint(self):
        # the flag answers and leaves: no per-file report lines
        proc = run_linter("en/ste-lint.py", "--version", "en/samples/ste.md")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("words=", proc.stdout)
        self.assertNotIn("violations", proc.stdout)

    def test_normal_run_still_lints(self):
        # without the flag the CLI behaves exactly as before
        proc = run_linter("en/ste-lint.py", "--max", "2", "en/samples/ste.md")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("words=", proc.stdout)


class RulepackSchemaTests(unittest.TestCase):
    def test_schema_fields_all_linters(self):
        for lang, (relpath, pid) in LINTERS.items():
            with self.subTest(lang=lang):
                module = load(relpath, f"ste_lint_version_{lang}")
                pack = module.RULEPACK
                self.assertEqual(pack["id"], pid)
                self.assertRegex(pack["version"], r"^\d{4}\.\d{2}$")
                self.assertRegex(pack["calibrated"], r"^\d{4}-\d{2}-\d{2}$")
                # calendar version agrees with the calibration date
                self.assertEqual(
                    pack["version"],
                    f"{pack['calibrated'][:4]}.{pack['calibrated'][5:7]}",
                )
                self.assertTrue(pack["target"].strip())
                # every pack names a target model generation with a dating
                self.assertRegex(pack["target"], r"\d{4}")
                # external sources, when present, are pinned and non-empty
                for source in pack.get("sources", {}).values():
                    self.assertTrue(source.strip())
        # the en pack pins the Kobak CSV it embedded (#290, landed a01b87b)
        module = load("en/ste-lint.py", "ste_lint_version_sources")
        self.assertIn("53db991", module.RULEPACK["sources"]["kobak-excess-vocab"])

    def test_print_version_returns_zero(self):
        module = load("en/ste-lint.py", "ste_lint_version_print")
        self.assertEqual(module.print_version(), 0)
        self.assertEqual(module.print_version(as_json=True), 0)

    def test_main_version_early_exit(self):
        for lang, (relpath, _pid) in LINTERS.items():
            with self.subTest(lang=lang):
                module = load(relpath, f"ste_lint_version_main_{lang}")
                self.assertEqual(module.main(["--version"]), 0)


if __name__ == "__main__":
    unittest.main()
