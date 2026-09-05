"""Tests for model_signatures: advisory per-model slop profiles.

W2.2 of the 2026-09 plan: the first profile (Claude 4.x) must separate
profile-flavored text from neutral text. Advisory only: the signature
report never changes the slop total or the exit verdict.
"""

import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

from tools.aslint import lint_tool
from tools.aslint.common import lint_text
from tools.aslint.model_signatures import (
    CONSISTENT_AT,
    PROFILES,
    both_sides_markers,
    meta_commentary_hits,
    model_signatures,
    profile_report,
    qualifier_stack_sentences,
)
from tools.aslint.prose_signals import prose_signals

ROOT = pathlib.Path(__file__).resolve().parents[1]

# qualifier stacks, meta-commentary, both-sidesism, uniform rhythm:
# every Claude 4.x signature at once, sentences padded to even length
CLAUDE_ISH = (
    "While there are certainly valid concerns, it is generally worth considering that the migration plan has clear merit. "
    "To be fair, it is true that costs may rise, although the budget already includes a reasonable contingency buffer. "
    "I should note that the timeline remains tight, and the team has committed to weekly checkpoints until launch day. "
    "It is worth mentioning that the vendor offered a discount, which reduces the first year cost by ten percent. "
    "There are valid arguments on both sides, and the choice between the platforms depends on team size mostly. "
    "The right answer depends on context, so the committee will review the pilot results before approving anything further. "
    "The team delivered the report on Monday morning without much fanfare or any discussion of the delays. "
    "The auditors reviewed the accounts on Tuesday and found no material errors in any quarterly filings whatsoever."
)

# varied lengths, distinct heads, no profile markers
NEUTRAL = (
    "I walked the dog this morning and the sky was grey and low. "
    "Halfway through the park it started raining, which I had not expected, so we ran home. "
    "The dog seemed to enjoy it more than me. When we got back I made coffee. "
    "It was warm and it helped. Rain kept tapping the window all afternoon."
)

# uniform rhythm but none of the lexical markers: structure alone
# must not flip the verdict
UNIFORM_PLAIN = (
    "The team delivered the report on Monday morning without much fanfare. "
    "The team delivered the summary on Tuesday afternoon with few comments. "
    "The team delivered the audit on Wednesday evening under quiet skies. "
    "The team delivered the memo on Thursday noon past the deadline. "
    "The team delivered the notes on Friday morning before the standup. "
    "The team delivered the plan on Saturday night after the review."
)


class PatternTests(unittest.TestCase):
    def test_qualifier_stack_sentences(self):
        stacks = qualifier_stack_sentences(CLAUDE_ISH)
        self.assertEqual(len(stacks), 2)
        self.assertFalse(qualifier_stack_sentences(NEUTRAL))

    def test_qualifier_stack_needs_two_distinct_hedges(self):
        one_hedge = "Certainly, the plan has merit and the team is ready to start."
        self.assertFalse(qualifier_stack_sentences(one_hedge))

    def test_meta_commentary_hits(self):
        self.assertEqual(len(meta_commentary_hits(CLAUDE_ISH)), 2)
        self.assertEqual(meta_commentary_hits(NEUTRAL), [])

    def test_both_sides_markers(self):
        self.assertEqual(
            both_sides_markers(CLAUDE_ISH),
            ["the right answer depends", "valid arguments on both sides"],
        )
        self.assertEqual(both_sides_markers(NEUTRAL), [])


class ProfileTests(unittest.TestCase):
    def test_profile_schema_fields(self):
        for spec in PROFILES.values():
            self.assertIn("label", spec)
            self.assertIn("calibrated", spec)
            self.assertIn("source", spec)
            self.assertTrue(spec["patterns"])
            for pattern in spec["patterns"]:
                self.assertIn(pattern["kind"], ("lexical", "structural"))
                self.assertIn(pattern["source"], ("community-reported", "measured"))
                self.assertRegex(pattern["calibrated"], r"^\d{4}-\d{2}-\d{2}$")
                self.assertTrue(pattern["id"])

    def test_claude_profile_fully_matched(self):
        report = profile_report(CLAUDE_ISH)
        self.assertEqual(report["profile"], "claude-4")
        self.assertEqual(report["matched"], len(report["patterns"]))
        self.assertEqual(report["verdict"], "consistent")
        for entry in report["patterns"].values():
            self.assertTrue(entry["matched"])

    def test_neutral_text_no_match(self):
        report = profile_report(NEUTRAL)
        self.assertEqual(report["matched"], 0)
        self.assertEqual(report["verdict"], "no match")

    def test_uniform_rhythm_alone_is_not_a_profile(self):
        report = profile_report(UNIFORM_PLAIN)
        self.assertTrue(report["patterns"]["even_rhythm"]["matched"])
        self.assertLess(report["matched"], CONSISTENT_AT)
        self.assertEqual(report["verdict"], "no match")

    def test_prose_reuse_matches_recompute(self):
        prose = prose_signals(CLAUDE_ISH)
        self.assertEqual(
            model_signatures(CLAUDE_ISH, prose=prose),
            model_signatures(CLAUDE_ISH),
        )

    def test_unknown_profile_raises(self):
        with self.assertRaises(ValueError):
            profile_report(NEUTRAL, profile_id="gpt-9")

    def test_model_signatures_covers_all_profiles(self):
        reports = model_signatures(CLAUDE_ISH)
        self.assertEqual(sorted(reports), sorted(PROFILES))


class IntegrationTests(unittest.TestCase):
    def test_lint_tool_carries_signatures(self):
        out = lint_tool.lint_text_tool(CLAUDE_ISH)
        self.assertIn("model_signatures", out["result"])
        self.assertEqual(out["result"]["model_signatures"]["claude-4"]["verdict"], "consistent")
        self.assertIn("prose_signals", out["result"])

    def test_signatures_never_touch_totals(self):
        _, raw = lint_text(CLAUDE_ISH)
        wrapped = lint_tool.lint_text_tool(CLAUDE_ISH)["result"]
        self.assertEqual(wrapped["total"], raw["total"])
        self.assertEqual(wrapped["slop"], raw["slop"])

    def test_cli_json_contains_signatures(self):
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as fh:
            fh.write(CLAUDE_ISH)
            path = fh.name
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "aslint" / "lint_tool.py"), path],
            capture_output=True,
            text=True,
        )
        pathlib.Path(path).unlink()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        result = payload["results"][0]["result"]
        self.assertIn("model_signatures", result)
        self.assertEqual(result["model_signatures"]["claude-4"]["verdict"], "consistent")


if __name__ == "__main__":
    unittest.main()
