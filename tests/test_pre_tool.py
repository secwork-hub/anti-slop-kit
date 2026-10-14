#!/usr/bin/env python3
"""Tests for the write-time gate. Standard library only."""

import json
import os
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
PRE_TOOL = ROOT / "tools" / "aslint" / "pre_tool.py"

CLEAN = "The proxy restarts after a config change. Check the logs first."
SLOP = ("This document utilizes seamless solutions to facilitate robust "
        "outcomes. We leverage cutting-edge technologies to empower users "
        "and harness innovation at every possible turn, delving into "
        "myriad possibilities for stakeholders across the landscape.")


def run_gate(payload, args=None, env_extra=None):
    env = os.environ.copy()
    env.update(env_extra or {})
    return subprocess.run(
        [sys.executable, str(PRE_TOOL)] + (args or []),
        input=json.dumps(payload) if not isinstance(payload, str) else payload,
        capture_output=True, text=True, cwd=str(ROOT), env=env)


def write_payload(content, path="docs/draft.md"):
    return {"tool_name": "Write",
            "tool_input": {"file_path": path, "content": content}}


class TestWriteTimeGate(unittest.TestCase):

    def test_clean_write_passes_silently(self):
        proc = run_gate(write_payload(CLEAN))
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stderr, "")

    def test_slop_write_is_blocked_with_findings(self):
        proc = run_gate(write_payload(SLOP))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("anti-slop gate", proc.stderr)
        self.assertIn("per 100 words", proc.stderr)

    def test_code_files_are_not_gated(self):
        proc = run_gate(write_payload(SLOP, path="src/main.py"))
        self.assertEqual(proc.returncode, 0)

    def test_edit_new_string_is_gated(self):
        payload = {"tool_name": "Edit",
                   "tool_input": {"file_path": "README.md",
                                  "old_string": "old",
                                  "new_string": SLOP}}
        proc = run_gate(payload)
        self.assertEqual(proc.returncode, 2)

    def test_multiedit_joins_new_strings(self):
        payload = {"tool_name": "MultiEdit",
                   "tool_input": {"file_path": "README.md",
                                  "edits": [{"old_string": "a",
                                             "new_string": CLEAN},
                                            {"old_string": "b",
                                             "new_string": SLOP}]}}
        proc = run_gate(payload)
        self.assertEqual(proc.returncode, 2)

    def test_max_flag_overrides_default(self):
        proc = run_gate(write_payload(SLOP), args=["--max", "100"])
        self.assertEqual(proc.returncode, 0)

    def test_env_var_overrides_default(self):
        proc = run_gate(write_payload(SLOP),
                        env_extra={"ANTI_SLOP_MAX": "100"})
        self.assertEqual(proc.returncode, 0)

    def test_malformed_payload_fails_open(self):
        proc = run_gate("this is not json")
        self.assertEqual(proc.returncode, 0)

    def test_unrecognized_shape_fails_open(self):
        proc = run_gate({"tool_name": "Bash",
                         "tool_input": {"command": "echo hi"}})
        self.assertEqual(proc.returncode, 0)

    def test_empty_content_passes(self):
        proc = run_gate(write_payload(""))
        self.assertEqual(proc.returncode, 0)


if __name__ == "__main__":
    unittest.main()
