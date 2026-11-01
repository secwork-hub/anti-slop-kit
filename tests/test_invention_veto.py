"""Invention veto: a rewrite must not introduce specifics the source lacked.

`lost_tokens` has always caught the bits a rewrite drops. The other
direction was open: a rewrite that adds a number, an underscore
identifier or a URL the source never carried passed `validate_rewrite`
silently, because the score could still fall. An added specific is the
one damage a deterministic check can prove without reading the text, so
it is now a reject reason next to the lost tokens.

Re-formatting a number is not an invention. "1,000" rewritten as "1000"
loses the original token and gains a variant of it; the gained side is
compared through a small set of canonical forms so the same edit is not
reported twice as both a loss and a fabrication. The bias is deliberate:
a blocking gate that cries wolf gets disabled, so an ambiguous reformat
is treated as explained. `lost_tokens` keeps its exact comparison and is
not changed by this.
"""

import unittest

from tools.aslint import common, rewrite_tool


class TestGainedTokens(unittest.TestCase):
    """gained_tokens is the mirror image of lost_tokens."""

    def test_no_gain_on_identical_text(self):
        text = "Set retries to 3 and read max_attempts in config.\n"
        gained = common.gained_tokens(text, text)
        self.assertEqual(gained, {"numbers": [], "identifiers": [], "urls": []})

    def test_invented_number_is_reported(self):
        source = "The job retries.\n"
        rewrite = "The job retries 3 times.\n"
        self.assertEqual(common.gained_tokens(source, rewrite)["numbers"], ["3"])

    def test_invented_identifier_is_reported(self):
        source = "Set the retry limit in the config file.\n"
        rewrite = "Set max_attempts in the config file.\n"
        self.assertEqual(common.gained_tokens(source, rewrite)["identifiers"], ["max_attempts"])

    def test_invented_url_is_reported(self):
        source = "See the docs.\n"
        rewrite = "See https://example.com/docs.\n"
        self.assertEqual(common.gained_tokens(source, rewrite)["urls"], ["https://example.com/docs"])

    def test_reformatted_number_is_not_an_invention(self):
        # "1,000" -> "1000" is a formatting change. The original token is
        # gone, so lost_tokens still reports it; gained_tokens must not
        # call the same edit a fabrication on top of that.
        source = "The budget was 1,000 units.\n"
        rewrite = "The budget was 1000 units.\n"
        self.assertEqual(common.gained_tokens(source, rewrite)["numbers"], [])
        self.assertEqual(common.lost_tokens(source, rewrite)["numbers"], ["1,000"])

    def test_decimal_separator_change_is_not_an_invention(self):
        source = "Latency was 1.5 seconds.\n"
        rewrite = "Latency was 1,5 seconds.\n"
        self.assertEqual(common.gained_tokens(source, rewrite)["numbers"], [])

    def test_number_absent_from_every_variant_is_an_invention(self):
        source = "The budget was 1,000 units.\n"
        rewrite = "The budget was 1,000 units and 42 spare.\n"
        self.assertEqual(common.gained_tokens(source, rewrite)["numbers"], ["42"])

    def test_symmetry_with_lost_tokens(self):
        source = "Retries: 3.\n"
        rewrite = "Retries: 5.\n"
        self.assertEqual(common.gained_tokens(source, rewrite)["numbers"], ["5"])
        self.assertEqual(common.lost_tokens(source, rewrite)["numbers"], ["3"])

    def test_gained_lists_are_sorted_and_unique(self):
        source = "Empty.\n"
        rewrite = "Set b_key and a_key, then 9 and 2 and 9 again.\n"
        gained = common.gained_tokens(source, rewrite)
        self.assertEqual(gained["identifiers"], ["a_key", "b_key"])
        self.assertEqual(gained["numbers"], ["2", "9"])


class TestValidateRewriteInvention(unittest.TestCase):
    """validate_rewrite rejects an invented specific even when the score falls."""

    ORIGINAL = (
        "# Cache\n\n"
        "The service basically caches responses, and it is important to note that "
        "it really helps latency.\n"
    )

    def test_invented_number_rejects(self):
        rewrite = "# Cache\n\nThe service caches responses for 30 seconds.\n"
        result = rewrite_tool.validate_rewrite(self.ORIGINAL, rewrite)
        self.assertEqual(result["verdict"], "reject")
        self.assertEqual(result["invention"]["numbers"], ["30"])
        self.assertTrue(
            any("invented numbers" in r for r in result["reasons"]),
            result["reasons"],
        )

    def test_clean_rewrite_still_accepts(self):
        rewrite = "# Cache\n\nThe service caches responses.\n"
        result = rewrite_tool.validate_rewrite(self.ORIGINAL, rewrite)
        self.assertEqual(result["verdict"], "accept", result["reasons"])
        self.assertEqual(result["reasons"], [])
        self.assertEqual(
            result["invention"], {"numbers": [], "identifiers": [], "urls": []}
        )

    def test_fidelity_key_is_untouched(self):
        # the lost-token report keeps its name and shape, so existing
        # consumers of "fidelity" do not move
        rewrite = "# Cache\n\nThe service caches responses for 30 seconds.\n"
        result = rewrite_tool.validate_rewrite(self.ORIGINAL, rewrite)
        self.assertIn("fidelity", result)
        self.assertEqual(set(result["fidelity"]), {"numbers", "identifiers", "urls"})

    def test_invention_and_loss_are_reported_together(self):
        source = "Timeout is 30 seconds.\n"
        rewrite = "Timeout is 60 seconds.\n"
        result = rewrite_tool.validate_rewrite(source, rewrite)
        self.assertEqual(result["verdict"], "reject")
        self.assertEqual(result["fidelity"]["numbers"], ["30"])
        self.assertEqual(result["invention"]["numbers"], ["60"])
        self.assertEqual(len(result["reasons"]), 2)

    def test_cli_exit_code_is_one_on_invention(self):
        import contextlib
        import io
        import pathlib
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            orig = pathlib.Path(tmp) / "original.md"
            rew = pathlib.Path(tmp) / "rewrite.md"
            orig.write_text(self.ORIGINAL, encoding="utf-8")
            rew.write_text("# Cache\n\nThe service caches responses for 30 seconds.\n", encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = rewrite_tool.main([str(orig), str(rew)])
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
