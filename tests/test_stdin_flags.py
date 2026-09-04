"""Stdin mode and strict flag handling parity for the linters (#269).

en reads stdin when given no file arguments; de/fr promised the same in
their usage line but exited 2, and both swallowed unknown --flags
silently where en/ru/es exit 2 with an error.
"""

import json
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class StdinAndFlagsDeFr(unittest.TestCase):
    """de/fr behave like en: a real stdin mode and strict flag parsing."""

    def run_linter(self, linter, args, stdin_text=None):
        return subprocess.run(
            [sys.executable, str(ROOT / linter)] + args,
            input=stdin_text,
            capture_output=True,
            text=True,
        )

    def test_stdin_mode_returns_a_result(self):
        """The usage line promises `cat draft.md | ...` — it must work."""
        for linter in ("de/de-ste-lint.py", "fr/fr-ste-lint.py"):
            proc = self.run_linter(linter, [], "Der Server startet den Dienst.\n")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertIn("<stdin>", payload)
            self.assertIn("total_per100w", payload["<stdin>"])

    def test_unknown_option_exits_2(self):
        """A mistyped flag must not run silently (de/fr used to `continue`)."""
        for linter in ("de/de-ste-lint.py", "fr/fr-ste-lint.py"):
            proc = self.run_linter(linter, ["--bogus", "irrelevant.md"])
            self.assertEqual(proc.returncode, 2)
            self.assertIn("unknown option", proc.stderr)


if __name__ == "__main__":
    unittest.main()
