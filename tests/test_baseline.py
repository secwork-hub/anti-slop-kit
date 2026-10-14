#!/usr/bin/env python3
"""Tests for the lint tool baseline modes. Standard library only."""

import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
LINT_TOOL = ROOT / "tools" / "aslint" / "lint_tool.py"

MILD = ("The proxy restarts after a config change. Check the logs when "
        "the service does not answer.")
SLOP = ("This document utilizes seamless solutions to facilitate robust "
        "outcomes. We leverage cutting-edge technologies to empower users "
        "and harness innovation at every possible turn.")


def run_tool(args, cwd):
    proc = subprocess.run([sys.executable, str(LINT_TOOL)] + args,
                          capture_output=True, text=True, cwd=str(cwd))
    payload = json.loads(proc.stdout) if proc.stdout.strip() else None
    return proc, payload


class BaselineCase(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, name, text):
        path = self.dir / name
        path.write_text(text, encoding="utf-8")
        return name

    def baseline_data(self):
        return json.loads(
            (self.dir / ".anti-slop-baseline.json").read_text(
                encoding="utf-8"))


class TestBaselineWrite(BaselineCase):

    def test_write_records_score(self):
        self.write("draft.md", MILD)
        proc, payload = run_tool(["--baseline-write", "draft.md"], self.dir)
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(payload["tool"], "baseline_write")
        data = self.baseline_data()
        self.assertIn("draft.md", data["files"])
        self.assertIn("per100w", data["files"]["draft.md"])

    def test_write_needs_files(self):
        proc, payload = run_tool(["--baseline-write"], self.dir)
        self.assertEqual(proc.returncode, 2)
        self.assertFalse(payload["ok"])

    def test_write_rejects_stdin(self):
        proc, _ = run_tool(["--baseline-write", "--stdin"], self.dir)
        self.assertEqual(proc.returncode, 2)


class TestBaselineGate(BaselineCase):

    def test_gate_passes_at_recorded_score(self):
        self.write("draft.md", MILD)
        run_tool(["--baseline-write", "draft.md"], self.dir)
        proc, payload = run_tool(["--baseline", "draft.md"], self.dir)
        self.assertEqual(proc.returncode, 0)
        status = payload["results"][0]["baseline"]["status"]
        self.assertEqual(status, "pass")

    def test_gate_fails_when_score_worsens(self):
        self.write("draft.md", MILD)
        run_tool(["--baseline-write", "draft.md"], self.dir)
        self.write("draft.md", MILD + "\n\n" + SLOP + "\n\n" + SLOP)
        proc, payload = run_tool(["--baseline", "draft.md"], self.dir)
        self.assertEqual(proc.returncode, 1)
        baseline = payload["results"][0]["baseline"]
        self.assertEqual(baseline["status"], "fail")
        self.assertGreater(baseline["score"], baseline["limit"])

    def test_untracked_file_gates_at_max(self):
        self.write("sloppy.md", SLOP + " " + SLOP)
        proc, payload = run_tool(["--baseline", "--max", "0", "sloppy.md"],
                                 self.dir)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(payload["results"][0]["baseline"]["status"],
                         "untracked-fail")

    def test_gate_rejects_stdin(self):
        proc, _ = run_tool(["--baseline", "--stdin"], self.dir)
        self.assertEqual(proc.returncode, 2)


class TestBaselinePrune(BaselineCase):

    def test_prune_drops_missing_files(self):
        self.write("draft.md", MILD)
        run_tool(["--baseline-write", "draft.md"], self.dir)
        (self.dir / "draft.md").unlink()
        proc, payload = run_tool(["--baseline-prune"], self.dir)
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(payload["removed"], ["draft.md"])
        self.assertEqual(self.baseline_data()["files"], {})


if __name__ == "__main__":
    unittest.main()
