"""Tests for tools/aslint/sanitize_tool.py.

The cleaner is ported and corrected from an MIT design; these tests pin the
two corrections (Cyrillic-aware joiners, typography off by default) plus the
preserve/replace/report behaviour, idempotency, the Cf backstop, and the CLI
contract (one JSON object on stdout, exit 0/1/2, atomic --fix that keeps the
newline style).

Every invisible/exotic character below is written as an escape sequence on
purpose: scripts/check_control_chars.py scans tests/ and a literal zero-width
byte in this file would fail the very gate the tool exists to satisfy.
"""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from tools.aslint import sanitize_tool


class WithTmpDir(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp_path = Path(self._tmp.name)


def captured(fn, *args, **kwargs):
    """Run fn(), return (result, stdout_text)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        result = fn(*args, **kwargs)
    return result, buf.getvalue()


def by_codepoint(findings):
    """Index a findings list by its codepoint label."""
    return {f["codepoint"]: f for f in findings}


class TestCharacterClasses(unittest.TestCase):
    """The pure clean()/scan() behaviour, character class by class."""

    def test_removes_zero_width_bidi_and_tag_characters(self):
        """Zero-width space, a bidi override and a tag char are all deleted."""
        text = "a\u200bb\u202ec\U000e0041d"
        cleaned, findings = sanitize_tool.clean(text)
        self.assertEqual(cleaned, "abcd")
        actions = by_codepoint(findings)
        self.assertEqual(actions["U+200B"]["action"], "removed")
        self.assertEqual(actions["U+202E"]["action"], "removed")
        self.assertEqual(actions["U+E0041"]["action"], "removed")

    def test_emoji_zwj_sequence_survives_byte_identical(self):
        """A family emoji keeps both of its ZWJ joiners (load-bearing)."""
        text = "\U0001f468\u200d\U0001f469\u200d\U0001f467"
        cleaned, findings = sanitize_tool.clean(text)
        self.assertEqual(cleaned, text)
        self.assertEqual(cleaned.encode("utf-8"), text.encode("utf-8"))
        kept = [f for f in findings if f["codepoint"] == "U+200D"]
        self.assertEqual(len(kept), 2)
        for f in kept:
            self.assertTrue(f["action"].startswith("kept"))

    def test_variation_selector_in_heart_survives(self):
        """VS16 on the heavy black heart is load-bearing and stays."""
        text = "\u2764\ufe0f"
        cleaned, findings = sanitize_tool.clean(text)
        self.assertEqual(cleaned, text)
        vs = by_codepoint(findings)["U+FE0F"]
        self.assertTrue(vs["action"].startswith("kept"))

    def test_devanagari_zwnj_survives(self):
        """ka + virama + ZWNJ + ssa: the ZWNJ is part of the Indic cluster."""
        text = "\u0915\u094d\u200c\u0937"
        cleaned, findings = sanitize_tool.clean(text)
        self.assertEqual(cleaned, text)
        self.assertTrue(by_codepoint(findings)["U+200C"]["action"].startswith("kept"))

    def test_zwj_between_cyrillic_words_is_stripped_fixes_competitor_latin_bug(self):
        """The competitor bug: ord(neighbour) < 0x0300 made Cyrillic non-plain,
        so a ZWJ between two Russian words was never stripped. Russian is a
        first-class language here, so it must be stripped now."""
        text = "привет\u200dмир"
        cleaned, findings = sanitize_tool.clean(text)
        self.assertEqual(cleaned, "приветмир")
        self.assertEqual(by_codepoint(findings)["U+200D"]["action"], "removed")

    def test_exotic_spaces_become_plain_space(self):
        """NBSP and thin space are replaced with an ordinary space."""
        text = "a\u00a0b\u2009c"
        cleaned, findings = sanitize_tool.clean(text)
        self.assertEqual(cleaned, "a b c")
        actions = by_codepoint(findings)
        self.assertEqual(actions["U+00A0"]["action"], "replaced")
        self.assertEqual(actions["U+2009"]["action"], "replaced")

    def test_guillemets_untouched_in_every_mode(self):
        """Russian guillemets are never touched, with or without the flag."""
        text = "«ёлочки»"
        for flag in (False, True):
            cleaned, findings = sanitize_tool.clean(text, flag)
            self.assertEqual(cleaned, text)
            self.assertEqual(findings, [])

    def test_typography_off_by_default_and_opt_in(self):
        """Curly quotes and the ellipsis are report-only until you opt in."""
        text = "\u201chi\u201d \u2018x\u2019 \u2026"
        cleaned, findings = sanitize_tool.clean(text)
        self.assertEqual(cleaned, text)
        reported = {f["codepoint"] for f in findings if f["action"] == "reported"}
        self.assertIn("U+201C", reported)
        self.assertIn("U+2026", reported)

        cleaned2, findings2 = sanitize_tool.clean(text, normalize_typography=True)
        self.assertEqual(cleaned2, '"hi" \'x\' ...')
        replaced = {f["codepoint"] for f in findings2 if f["action"] == "replaced"}
        self.assertIn("U+201C", replaced)
        self.assertIn("U+2026", replaced)

    def test_em_dash_reported_never_changed(self):
        """The em dash is an editorial call: reported in every mode, never edited."""
        text = "a\u2014b"
        for flag in (False, True):
            cleaned, findings = sanitize_tool.clean(text, flag)
            self.assertEqual(cleaned, text)
            em = by_codepoint(findings)["U+2014"]
            self.assertEqual(em["action"], "reported")

    def test_cf_backstop_deletes_format_char_outside_explicit_tables(self):
        """U+FFF9 INTERLINEAR ANNOTATION ANCHOR is category Cf but sits one past
        the explicit U+FFF0-U+FFF8 delete range, so only the backstop catches it.
        """
        text = "a\ufff9b"
        cleaned, findings = sanitize_tool.clean(text)
        self.assertEqual(cleaned, "ab")
        f = by_codepoint(findings)["U+FFF9"]
        self.assertEqual(f["action"], "removed")
        self.assertEqual(f["category"], "Cf")

    def test_clean_is_idempotent(self):
        """clean(clean(t, f)[0], f)[0] == clean(t, f)[0] across mixed inputs."""
        samples = [
            "a\u200bb\u00a0c\u2014d\U0001f468\u200d\U0001f469",
            "привет\u200dмир \u201chi\u201d",
            "\u2764\ufe0f \u0915\u094d\u200c\u0937",
            "x\U000e0041y\u202ez",
            "a\u3000\u200d\u3000b",  # exotic space next to a joiner: the tricky case
        ]
        for flag in (False, True):
            for text in samples:
                once, _ = sanitize_tool.clean(text, flag)
                twice, _ = sanitize_tool.clean(once, flag)
                self.assertEqual(twice, once, f"not idempotent (flag={flag}): {text!r}")


class TestScanAndFindingShape(unittest.TestCase):
    """scan() reports without mutating; the finding shape is stable."""

    def test_scan_reports_without_mutating(self):
        text = "a\u200bb"
        result = sanitize_tool.scan(text)
        self.assertEqual(result["tool"], "sanitize")
        self.assertTrue(result["ok"])
        self.assertFalse(result["clean"])
        self.assertFalse(result["fixed"])
        self.assertIsNone(result["path"])
        self.assertEqual(result["invisible_removed"], 1)
        self.assertEqual(text, "a\u200bb")  # the input string is untouched

    def test_finding_shape_and_position(self):
        text = "ab\ncd\u200bef"
        _, findings = sanitize_tool.clean(text)
        self.assertEqual(len(findings), 1)
        f = findings[0]
        self.assertEqual(
            set(f), {"line", "offset", "codepoint", "name", "category", "action"}
        )
        self.assertEqual(f["line"], 2)  # 1-based
        self.assertEqual(f["offset"], 2)  # column within the line, after "cd"
        self.assertEqual(f["codepoint"], "U+200B")
        self.assertEqual(f["category"], "Cf")
        self.assertTrue(f["name"])


class TestCli(WithTmpDir):
    """The CLI contract: one JSON object, exit codes, atomic --fix."""

    def test_stdout_is_exactly_one_json_object(self):
        p = self.tmp_path / "d.md"
        p.write_bytes("a\u200bb\u202ec".encode("utf-8"))
        _rc, out = captured(sanitize_tool.main, [str(p)])
        obj = json.loads(out)  # raises if stdout carries anything but one value
        self.assertIsInstance(obj, dict)
        self.assertEqual(obj["tool"], "sanitize")

    def test_report_mode_exits_1_with_findings(self):
        p = self.tmp_path / "draft.md"
        p.write_bytes("a\u200bb".encode("utf-8"))
        rc, out = captured(sanitize_tool.main, [str(p)])
        self.assertEqual(rc, 1)
        obj = json.loads(out)
        self.assertEqual(obj["path"], str(p))
        self.assertFalse(obj["clean"])
        self.assertFalse(obj["fixed"])
        self.assertEqual(obj["invisible_removed"], 1)
        # report mode must not touch the file
        self.assertEqual(p.read_bytes(), "a\u200bb".encode("utf-8"))

    def test_report_mode_exits_0_when_clean(self):
        p = self.tmp_path / "clean.md"
        p.write_bytes("plain ascii text\n".encode("utf-8"))
        rc, out = captured(sanitize_tool.main, [str(p)])
        self.assertEqual(rc, 0)
        obj = json.loads(out)
        self.assertTrue(obj["clean"])
        self.assertEqual(obj["findings"], [])

    def test_missing_file_exits_2(self):
        rc, out = captured(sanitize_tool.main, [str(self.tmp_path / "nope.md")])
        self.assertEqual(rc, 2)
        obj = json.loads(out)
        self.assertFalse(obj["ok"])
        self.assertIn("error", obj)

    def test_output_with_two_inputs_exits_2(self):
        a = self.tmp_path / "a.md"
        b = self.tmp_path / "b.md"
        a.write_bytes(b"x")
        b.write_bytes(b"y")
        rc, out = captured(
            sanitize_tool.main, [str(a), str(b), "-o", str(self.tmp_path / "o.md")]
        )
        self.assertEqual(rc, 2)
        self.assertFalse(json.loads(out)["ok"])

    def test_no_args_exits_2(self):
        rc, out = captured(sanitize_tool.main, [])
        self.assertEqual(rc, 2)
        self.assertFalse(json.loads(out)["ok"])

    def test_unknown_option_exits_2(self):
        rc, out = captured(sanitize_tool.main, ["--bogus"])
        self.assertEqual(rc, 2)
        self.assertFalse(json.loads(out)["ok"])

    def test_help_exits_0(self):
        rc, out = captured(sanitize_tool.main, ["--help"])
        self.assertEqual(rc, 0)
        self.assertIn("sanitize", out.lower())

    def test_fix_rewrites_in_place_keeps_lf_and_second_scan_is_clean(self):
        p = self.tmp_path / "draft.md"
        p.write_bytes("Hello\u00a0world\u200b!\nsecond\u2003line\n".encode("utf-8"))
        rc, out = captured(sanitize_tool.main, [str(p), "--fix"])
        self.assertEqual(rc, 0)
        self.assertTrue(json.loads(out)["fixed"])
        data = p.read_bytes()
        self.assertEqual(data, b"Hello world!\nsecond line\n")
        self.assertNotIn(b"\r", data)
        rc2, out2 = captured(sanitize_tool.main, [str(p)])
        self.assertEqual(rc2, 0)
        self.assertTrue(json.loads(out2)["clean"])

    def test_fix_preserves_crlf(self):
        p = self.tmp_path / "crlf.md"
        p.write_bytes("a\u200bb\r\nc\u00a0d\r\n".encode("utf-8"))
        rc, _out = captured(sanitize_tool.main, [str(p), "--fix"])
        self.assertEqual(rc, 0)
        data = p.read_bytes()
        self.assertEqual(data, b"ab\r\nc d\r\n")
        self.assertIn(b"\r\n", data)

    def test_fix_on_a_clean_file_leaves_it_alone(self):
        """--fix is a repair, not a touch. -o is a requested artefact.

        A sweep over a repository must not rewrite the files it found clean:
        every rewrite bumps mtime and shows up in a diff as a change to
        nothing. An explicit -o OUT is the caller asking for that file, so it
        is written whether or not anything needed repair.
        """
        p = self.tmp_path / "clean.md"
        p.write_bytes(b"plain ascii text\n")
        old = 1_000_000_000
        os.utime(p, (old, old))

        rc, out = captured(sanitize_tool.main, [str(p), "--fix"])
        self.assertEqual(rc, 0)
        obj = json.loads(out)
        self.assertTrue(obj["clean"])
        self.assertFalse(obj["fixed"])
        self.assertEqual(int(p.stat().st_mtime), old)

        dst = self.tmp_path / "copy.md"
        rc2, out2 = captured(sanitize_tool.main, [str(p), "-o", str(dst)])
        self.assertEqual(rc2, 0)
        self.assertTrue(json.loads(out2)["fixed"])
        self.assertEqual(dst.read_bytes(), b"plain ascii text\n")

    def test_fix_with_two_files_fixes_each_in_place(self):
        a = self.tmp_path / "a.md"
        b = self.tmp_path / "b.md"
        a.write_bytes("x\u200b".encode("utf-8"))
        b.write_bytes("y\u200b".encode("utf-8"))
        rc, out = captured(sanitize_tool.main, [str(a), str(b), "--fix"])
        self.assertEqual(rc, 0)
        self.assertEqual(a.read_bytes(), b"x")
        self.assertEqual(b.read_bytes(), b"y")
        obj = json.loads(out)
        self.assertTrue(obj["fixed"])
        self.assertIsNone(obj["path"])  # more than one input -> no single path

    def test_output_writes_a_cleaned_copy_and_leaves_the_source(self):
        src = self.tmp_path / "src.md"
        src.write_bytes("a\u200bb".encode("utf-8"))
        dst = self.tmp_path / "dst.md"
        rc, out = captured(sanitize_tool.main, [str(src), "-o", str(dst)])
        self.assertEqual(rc, 0)
        self.assertEqual(dst.read_bytes(), b"ab")
        self.assertEqual(src.read_bytes(), "a\u200bb".encode("utf-8"))
        obj = json.loads(out)
        self.assertTrue(obj["fixed"])
        self.assertEqual(obj["path"], str(src))

    def test_stdin_report_mode(self):
        in_buf = io.StringIO("a\u200bb")
        out_buf = io.StringIO()
        old_stdin = sys.stdin
        sys.stdin = in_buf
        try:
            with contextlib.redirect_stdout(out_buf):
                rc = sanitize_tool.main(["--stdin"])
        finally:
            sys.stdin = old_stdin
        self.assertEqual(rc, 1)
        obj = json.loads(out_buf.getvalue())
        self.assertIsNone(obj["path"])
        self.assertEqual(obj["invisible_removed"], 1)

    def test_stdin_fix_without_output_exits_2(self):
        """--fix on a stream has nowhere to write in place, and stdout is
        reserved for the JSON result, so this is a usage error."""
        rc, out = captured(sanitize_tool.main, ["--stdin", "--fix"])
        self.assertEqual(rc, 2)
        self.assertFalse(json.loads(out)["ok"])


class TestVerdictSemantics(WithTmpDir):
    """`clean` means "needs no repair", not "nothing was noticed".

    The kit's Russian rules require the em dash, and an emoji ZWJ that survives
    is doing its job. Counting either as a negative verdict would fail our own
    clean samples, which is how a hygiene tool gets switched off.
    """

    def verdict(self, text):
        path = self.tmp_path / "draft.md"
        path.write_text(text, encoding="utf-8")
        rc, out = captured(sanitize_tool.main, [str(path)])
        return rc, json.loads(out)

    def test_em_dash_alone_is_not_a_negative_verdict(self):
        rc, obj = self.verdict("The cache stores the response \u2014 for 30 seconds.\n")
        self.assertEqual(rc, 0)
        self.assertTrue(obj["clean"])
        self.assertEqual(obj["invisible_removed"], 0)
        self.assertEqual(by_codepoint(obj["findings"])["U+2014"]["action"], "reported")

    def test_a_kept_joiner_is_not_a_negative_verdict(self):
        rc, obj = self.verdict("Family: \U0001f468\u200d\U0001f469\u200d\U0001f467\n")
        self.assertEqual(rc, 0)
        self.assertTrue(obj["clean"])
        self.assertTrue(all(f["action"].startswith("kept") for f in obj["findings"]))

    def test_curly_quotes_without_the_flag_are_not_a_negative_verdict(self):
        rc, obj = self.verdict("He said \u201cstop\u201d and left\u2026\n")
        self.assertEqual(rc, 0)
        self.assertTrue(obj["clean"])

    def test_a_removed_character_is_a_negative_verdict(self):
        rc, obj = self.verdict("a\u200bb\n")
        self.assertEqual(rc, 1)
        self.assertFalse(obj["clean"])

    def test_the_kits_own_clean_samples_pass_the_sanitizer(self):
        root = Path(__file__).resolve().parents[1]
        for sample in ("en/samples/ste.md", "ru/samples/utr.md"):
            with self.subTest(sample=sample):
                rc, out = captured(sanitize_tool.main, [str(root / sample)])
                obj = json.loads(out)
                self.assertEqual(rc, 0, obj["findings"])
                self.assertTrue(obj["clean"], obj["findings"])


if __name__ == "__main__":
    unittest.main()
