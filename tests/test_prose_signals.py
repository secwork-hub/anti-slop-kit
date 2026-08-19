"""Tests for prose_signals: advisory LLM-prose statistics.

Ported signals from the Lynote free-ai-detector heuristic (MIT).
Advisory only: must never change the slop total.
"""

import textwrap
import unittest

from tools.aslint import lint_tool
from tools.aslint.prose_signals import (
    _sentences, burstiness, prose_signals, staccato_punchlines,
    starter_repetition)

# uniform ~8-word sentences, repeated heads: the LLM tell
SLOPPY = (
    "This system is a robust solution for teams. "
    "This system is a robust platform for users. "
    "This system is a robust answer for admins. "
    "This system is a robust choice for buyers. "
    "This system is a robust option for sellers. "
    "This system is a robust fit for partners. "
    "This system is a robust tool for editors. "
    "This system is a robust path for reviewers."
)

# varied lengths, distinct heads: human rhythm
HUMAN = (
    "I walked the dog this morning and the sky was grey and low. "
    "Halfway through the park it started raining, which I had not "
    "expected, so we ran home. The dog seemed to enjoy it more than "
    "me. When we got back I made coffee. It was warm and it helped. "
    "Rain kept tapping the window all afternoon, and I watched it "
    "run down the glass for a while."
)

EXCLUDED_MARKDOWN = """# This system is a robust solution for teams.
- This system is a robust platform for users.
1. This system is a robust answer for admins.
> This system is a robust choice for buyers.
`This system is a robust option for sellers.`
```text
This system is a robust fit for partners.
This system is a robust tool for editors.
This system is a robust path for reviewers.
This system is a robust plan for operators.
This system is a robust guide for writers.
```
"""

INDENTED_CODE = "\n".join(
    f"    This system is a robust option for team {i}." for i in range(6)
)

# negative-parallelism staccato stack, the tell that survives rewrites
STACCATO = (
    "The archive covers twenty years of internal review records. "
    "No prior. No nostalgia. No taste. "
    "Each entry lists the reviewer, the date, and the verdict."
)

# ste.md-style short sentences with distinct openers: legitimate rhythm
SHORT_BUT_VARIED = (
    "Post the file. Check the status. Ship the build. "
    "Then read the report about the failed deploy in production."
)

HTML_COMMENT = "<!--\n" + "\n".join(
    f"This system is a robust option for team {i}." for i in range(6)
) + "\n-->"

UNCLOSED_HTML_COMMENT = "<!--\n" + "\n".join(
    f"This system is a robust option for team {i}." for i in range(6)
)


class ProseSignalsTest(unittest.TestCase):
    def test_uniform_rhythm_and_repeated_heads_flagged(self):
        sig = prose_signals(SLOPPY)
        self.assertGreaterEqual(sig["burstiness"], 0.8)
        self.assertGreaterEqual(sig["starter_repetition"], 0.3)
        self.assertIn("uniform_rhythm", sig["advisories"])
        self.assertIn("repeated_sentence_heads", sig["advisories"])

    def test_human_rhythm_clean(self):
        sig = prose_signals(HUMAN)
        self.assertEqual(sig["advisories"], [])

    def test_short_text_is_none(self):
        sig = prose_signals("Too short. To judge.")
        self.assertIsNone(sig["burstiness"])
        self.assertIsNone(sig["starter_repetition"])
        self.assertIsNone(sig["staccato_punchlines"])
        self.assertEqual(sig["advisories"], [])

    def test_staccato_punchlines_flagged(self):
        sig = prose_signals(STACCATO)
        self.assertTrue(sig["staccato_punchlines"])
        self.assertIn("staccato_punchlines", sig["advisories"])

    def test_short_sentences_with_distinct_openers_stay_clean(self):
        # the anchor is the repeated first word, not the length alone
        sig = prose_signals(SHORT_BUT_VARIED)
        self.assertFalse(sig["staccato_punchlines"])
        self.assertNotIn("staccato_punchlines", sig["advisories"])

    def test_staccato_advisory_never_touches_totals(self):
        from tools.aslint.common import lint_text
        _, raw = lint_text(STACCATO)
        wrapped = lint_tool.lint_text_tool(STACCATO)["result"]
        self.assertTrue(wrapped["prose_signals"]["staccato_punchlines"])
        self.assertEqual(wrapped["total"], raw["total"])
        self.assertEqual(wrapped["slop"], raw["slop"])

    def test_markdown_structure_and_code_do_not_count_as_prose(self):
        sig = prose_signals(EXCLUDED_MARKDOWN)
        self.assertIsNone(sig["burstiness"])
        self.assertIsNone(sig["starter_repetition"])
        self.assertEqual(sig["advisories"], [])

    def test_indented_code_does_not_count_as_prose(self):
        sig = prose_signals(INDENTED_CODE)
        self.assertEqual(_sentences(INDENTED_CODE), [])
        self.assertIsNone(sig["burstiness"])
        self.assertIsNone(sig["starter_repetition"])
        self.assertEqual(sig["advisories"], [])

    def test_html_comments_do_not_count_as_prose(self):
        sig = prose_signals(HTML_COMMENT)
        self.assertEqual(_sentences(HTML_COMMENT), [])
        self.assertIsNone(sig["burstiness"])
        self.assertIsNone(sig["starter_repetition"])
        self.assertEqual(sig["advisories"], [])

    def test_exclusion_paths_are_individually_load_bearing(self):
        # each category alone yields >= MIN_SENTENCES if its filter breaks,
        # so no path can be masked by another (assert on _sentences directly)
        for prefix in ("# ", "- ", "1. ", "> "):
            md = "\n".join(f"{prefix}This system is a robust option for team {i}."
                           for i in range(6))
            self.assertEqual(_sentences(md), [])
        # blank line between spans: otherwise paragraph-join merges them
        # into one sentence and a broken filter stays hidden
        inline = "\n\n".join(f"`This system is a robust option for team {i}.`"
                             for i in range(6))
        self.assertEqual(_sentences(inline), [])
        # ponytail: closed-fence leakage is unobservable while INLINE_CODE_RE
        # lives (it swallows the whole ```-to-``` span as one inline match);
        # fence stripping is defense-in-depth, tested via test_unclosed_fence_is_dropped

    def test_adjacent_prose_remains_measurable(self):
        sig = prose_signals(EXCLUDED_MARKDOWN + "\n" + SLOPPY)
        self.assertGreaterEqual(sig["burstiness"], 0.8)
        self.assertIn("uniform_rhythm", sig["advisories"])
        self.assertIn("repeated_sentence_heads", sig["advisories"])

    def test_prose_after_indented_code_remains_measurable(self):
        sig = prose_signals(INDENTED_CODE + "\n\n" + SLOPPY)
        self.assertGreaterEqual(sig["burstiness"], 0.8)
        self.assertIn("uniform_rhythm", sig["advisories"])
        self.assertIn("repeated_sentence_heads", sig["advisories"])

    def test_prose_after_html_comment_remains_measurable(self):
        sig = prose_signals(HTML_COMMENT + "\n\n" + SLOPPY)
        self.assertGreaterEqual(sig["burstiness"], 0.8)
        self.assertIn("uniform_rhythm", sig["advisories"])
        self.assertIn("repeated_sentence_heads", sig["advisories"])

    def test_cyrillic_routed_and_signals_present(self):
        ru = "\n".join("Система является надёжным решением для команды."
                       for _ in range(6))
        out = lint_tool.lint_text_tool(ru)
        self.assertEqual(out["lang"], "ru")
        self.assertIn("prose_signals", out["result"])

    def test_advisory_never_touches_totals(self):
        # advisory fires on SLOPPY but totals match the raw linter run
        from tools.aslint.common import lint_text
        _, raw = lint_text(SLOPPY)
        wrapped = lint_tool.lint_text_tool(SLOPPY)["result"]
        self.assertIn("uniform_rhythm", wrapped["prose_signals"]["advisories"])
        self.assertEqual(wrapped["total"], raw["total"])
        self.assertEqual(wrapped["slop"], raw["slop"])
        self.assertEqual(wrapped["total_per100w"],
                         round(raw["total"] / wrapped["words"] * 100, 2))
        self.assertEqual(wrapped["slop_per100w"],
                         round(raw["slop"] / wrapped["words"] * 100, 2))

    def test_hard_wrap_does_not_change_signals(self):
        # a sentence cut by line wrapping is still one sentence
        one_line = prose_signals(HUMAN)
        wrapped = prose_signals(textwrap.fill(HUMAN, width=40))
        self.assertEqual(one_line["burstiness"], wrapped["burstiness"])
        self.assertEqual(one_line["starter_repetition"], wrapped["starter_repetition"])

    def test_empty_inputs_are_none(self):
        self.assertIsNone(burstiness([]))
        self.assertIsNone(starter_repetition([]))

    def test_unclosed_fence_is_dropped(self):
        base = prose_signals(HUMAN)
        leaked = prose_signals(HUMAN + "\n```python\nprint(1)\nx = 2\n")
        self.assertEqual(base, leaked)

    def test_unclosed_html_comment_is_dropped(self):
        base = prose_signals(HUMAN)
        leaked = prose_signals(HUMAN + "\n" + UNCLOSED_HTML_COMMENT)
        self.assertEqual(base, leaked)


if __name__ == "__main__":
    unittest.main()
