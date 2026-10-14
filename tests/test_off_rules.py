#!/usr/bin/env python3
"""Tests for per-rule --off and the .anti-slop.yaml rules map."""

import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
EN = ROOT / "en" / "ste-lint.py"
RU = ROOT / "ru" / "ru-ste-lint.py"
DE = ROOT / "de" / "de-ste-lint.py"
FR = ROOT / "fr" / "fr-ste-lint.py"
LINT_TOOL = ROOT / "tools" / "aslint" / "lint_tool.py"
PRE_TOOL = ROOT / "tools" / "aslint" / "pre_tool.py"

EN_SLOP = ("This utilizes seamless solutions. We leverage cutting-edge "
           "technologies. Teams empower users.")


def run(script, args, cwd=None, stdin=None):
    return subprocess.run([sys.executable, str(script)] + args,
                          capture_output=True, text=True,
                          cwd=str(cwd or ROOT), input=stdin)


def config_for(rules):
    return "rules:\n" + "".join(f"  {r}: off\n" for r in rules)


class OffCase(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, name, text):
        p = self.dir / name
        p.write_text(text, encoding="utf-8")
        return p

    def fired_rules(self, text):
        """Rules that fire on the text, learned from the wrapper itself."""
        proc = run(LINT_TOOL, ["--stdin"], cwd=self.dir, stdin=text)
        payload = json.loads(proc.stdout)
        return {f["rule"] for f in payload["results"][0]["result"]["findings"]}


class TestCliOff(OffCase):

    def test_en_off_drops_rule_from_score_and_findings(self):
        p = self.write("s.md", EN_SLOP)
        base = json.loads(run(EN, ["--json", str(p)]).stdout)[str(p)]
        off = json.loads(run(EN, ["--json", "--off", "banned_word", str(p)]).stdout)[str(p)]
        self.assertIn("banned_word", base["violations"])
        self.assertNotIn("banned_word", off["violations"])
        self.assertLess(off["total"], base["total"])
        self.assertNotIn("banned_word",
                         {f["rule"] for f in off["findings"]})

    def test_en_off_inline_form(self):
        p = self.write("s.md", EN_SLOP)
        proc = run(EN, ["--json", "--off=banned_word", str(p)])
        payload = json.loads(proc.stdout)[str(p)]
        self.assertNotIn("banned_word", payload["violations"])

    def test_ru_off(self):
        p = self.write("s.md", "Одно; два; три. Четыре; пять.")
        base = json.loads(run(RU, ["--json", str(p)]).stdout)[str(p)]
        off = json.loads(run(RU, ["--json", "--off", "semicolon", str(p)]).stdout)[str(p)]
        self.assertGreater(base["violations"]["semicolon"], 0)
        self.assertNotIn("semicolon", off["violations"])
        self.assertLess(off["total"], base["total"])

    def test_de_off(self):
        p = self.write("s.md", "Das ist grundsätzlich falsch.")
        base = json.loads(run(DE, ["--json", str(p)]).stdout)[str(p)]
        off = json.loads(run(DE, ["--json", "--off", "banned", str(p)]).stdout)[str(p)]
        self.assertGreater(base["total"], off["total"])
        self.assertNotIn("banned", {f["type"] for f in off["findings"]})

    def test_fr_off(self):
        p = self.write("s.md", "C'est basiquement faux.")
        proc = run(FR, ["--json", "--off", "banned", str(p)])
        payload = json.loads(proc.stdout)[str(p)]
        self.assertNotIn("banned", {f["type"] for f in payload["findings"]})

    def test_unknown_rule_is_ignored(self):
        p = self.write("s.md", EN_SLOP)
        base = run(EN, ["--json", str(p)]).stdout
        off = run(EN, ["--json", "--off", "no_such_rule", str(p)]).stdout
        self.assertEqual(json.loads(base), json.loads(off))

    def test_off_needs_an_argument(self):
        proc = run(EN, ["--off"])
        self.assertEqual(proc.returncode, 2)


class TestConfigFile(OffCase):

    def test_config_disables_fired_rules_for_the_wrapper(self):
        fired = self.fired_rules(EN_SLOP)
        self.assertTrue(fired)
        self.write(".anti-slop.yaml", config_for(sorted(fired)))
        proc = run(LINT_TOOL, ["--stdin"], cwd=self.dir, stdin=EN_SLOP)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["results"][0]["result"]["total"], 0)

    def test_config_bad_value_is_an_error(self):
        self.write(".anti-slop.yaml", "rules:\n  banned_word: warn\n")
        proc = run(LINT_TOOL, ["--stdin"], cwd=self.dir, stdin=EN_SLOP)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("off", json.loads(proc.stdout)["error"])

    def test_pre_tool_honors_the_config(self):
        payload = {"tool_name": "Write",
                   "tool_input": {"file_path": "draft.md", "content": EN_SLOP}}
        blocked = run(PRE_TOOL, [], cwd=self.dir, stdin=json.dumps(payload))
        self.assertEqual(blocked.returncode, 2)
        fired = self.fired_rules(EN_SLOP)
        self.write(".anti-slop.yaml", config_for(sorted(fired)))
        passed = run(PRE_TOOL, [], cwd=self.dir, stdin=json.dumps(payload))
        self.assertEqual(passed.returncode, 0)


if __name__ == "__main__":
    unittest.main()
