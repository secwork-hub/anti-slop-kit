"""The exemption list is honest about what it switches off.

`.anti-slop-exempt` turns the whole gate off for a set of paths, so every entry
carries its reason in the file itself and this module holds the list to three
invariants: it parses, its globs still match something, and each entry is still
load-bearing. An exemption whose files no longer trip the gate is an exemption
to delete, and these tests say so instead of letting the list quietly widen.

The hook's shell logic is not exercised here - that needs a staged index - so
this module also pins the two facts that keep the list from going dead: the hook
reads the file, and the skip patterns it used to hardcode are gone.
"""

import fnmatch
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
EXEMPT = ROOT / ".anti-slop-exempt"
HOOK = ROOT / "hooks" / "pre-commit"

MIN_REASON_CHARS = 20
# The gate hooks/pre-commit runs by default: ANTI_SLOP_MAX=5, veto at minor.
GATE_ARGS = ("--max", "5", "--max-severity", "minor")

_FILES = None


def markdown_files():
    """Every markdown path in the repository, relative and posix. Cached."""
    global _FILES
    if _FILES is None:
        out = []
        for path in ROOT.rglob("*.md"):
            if not path.is_file():
                continue
            rel = path.relative_to(ROOT)
            if rel.parts and rel.parts[0] == ".git":
                continue
            out.append(rel.as_posix())
        _FILES = sorted(out)
    return _FILES


def linter_for(relpath):
    """The routing hooks/pre-commit uses: ru/ and *.ru.md go Russian, rest English."""
    if relpath.startswith("ru/") or relpath.endswith(".ru.md"):
        return "ru/ru-ste-lint.py"
    return "en/ste-lint.py"


def gate(relpath):
    """Run the hook's gate over one file. Returns the exit code."""
    return subprocess.run(
        [sys.executable, str(ROOT / linter_for(relpath)), *GATE_ARGS, str(ROOT / relpath)],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    ).returncode


def entry_lines():
    """The raw entry lines of the list: not blank, not a comment."""
    return [
        line
        for line in EXEMPT.read_text(encoding="utf-8").split("\n")
        if line.strip() and not line.lstrip().startswith("#")
    ]


def entries():
    """Parsed entries as (lineno, glob, reason).

    A malformed line still yields a tuple, so one broken row cannot hide every
    other entry from the tests that unpack them.
    """
    out = []
    for lineno, line in enumerate(EXEMPT.read_text(encoding="utf-8").split("\n"), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split("\t")
        out.append((lineno, parts[0], "\t".join(parts[1:])))
    return out


def matches(glob):
    return [p for p in markdown_files() if fnmatch.fnmatch(p, glob)]


class TestListFormat(unittest.TestCase):
    """Two TAB-separated fields: a glob and a reason worth reading."""

    def test_the_file_exists(self):
        self.assertTrue(EXEMPT.is_file(), f"{EXEMPT} is missing")

    def test_the_list_is_not_empty(self):
        self.assertTrue(entry_lines(), "the list has no entries at all")

    def test_every_entry_has_two_tab_separated_fields(self):
        for line in entry_lines():
            fields = line.split("\t")
            self.assertEqual(
                len(fields),
                2,
                f"expected GLOB<TAB>REASON, got {len(fields)} fields: {line[:60]!r}",
            )

    def test_every_entry_states_a_reason(self):
        for lineno, _glob, reason in entries():
            self.assertGreaterEqual(
                len(reason.strip()),
                MIN_REASON_CHARS,
                f"line {lineno}: an exemption with no reason is a gate switched off in silence",
            )

    def test_no_glob_is_empty_or_listed_twice(self):
        globs = []
        for lineno, glob, _reason in entries():
            self.assertTrue(glob.strip(), f"line {lineno}: empty glob")
            self.assertNotIn(glob, globs, f"line {lineno}: duplicate glob {glob!r}")
            globs.append(glob)

    def test_the_header_says_what_qualifies_and_what_does_not(self):
        head = EXEMPT.read_text(encoding="utf-8")
        self.assertIn("exhibit", head)
        self.assertIn("catalogue", head)
        self.assertIn("Nothing else qualifies", head)


class TestEntriesAreLoadBearing(unittest.TestCase):
    """No dead entries: each one still covers a file the gate would block."""

    def test_every_glob_matches_at_least_one_markdown_file(self):
        for lineno, glob, _reason in entries():
            self.assertTrue(
                matches(glob),
                f"line {lineno}: glob {glob!r} matches nothing in this repository",
            )

    def test_every_entry_still_covers_a_file_the_gate_would_block(self):
        """Measured through the hook's own routing, not each file's native linter.

        What decides whether an exemption is needed is what the hook runs. A
        Spanish baseline read by the English linter scores low, and that is the
        number that matters here, because that is the linter the hook picks.
        """
        for lineno, glob, _reason in entries():
            blocked = [rel for rel in matches(glob) if gate(rel) == 1]
            self.assertTrue(
                blocked,
                f"line {lineno}: nothing under {glob!r} trips {' '.join(GATE_ARGS)}, "
                "so the exemption is dead weight - delete it",
            )


class TestTheHookUsesTheList(unittest.TestCase):
    """The file is the single source, and the veto is on unless asked off."""

    def setUp(self):
        self.hook = HOOK.read_text(encoding="utf-8")

    def test_the_hook_reads_the_exemption_file(self):
        self.assertIn(".anti-slop-exempt", self.hook)
        self.assertIn("exempt_reason", self.hook)

    def test_the_hardcoded_skip_patterns_are_gone(self):
        """They moved into the list, where each one carries a reason."""
        for pattern in ("examples/*/before*.md", "*/samples/baseline.md"):
            found = [
                line
                for line in self.hook.split("\n")
                if pattern in line and not line.lstrip().startswith("#")
            ]
            self.assertEqual(found, [], f"{pattern} is still hardcoded in the hook")

    def test_the_veto_is_on_by_default_and_an_empty_value_turns_it_off(self):
        # `-` and not `:-`, so ANTI_SLOP_MAX_SEVERITY= yields empty rather than minor.
        self.assertIn('MAX_SEVERITY="${ANTI_SLOP_MAX_SEVERITY-minor}"', self.hook)

    def test_a_linter_without_tiers_falls_back_to_the_rate_gate(self):
        self.assertIn('rc" -eq 2', self.hook)


if __name__ == "__main__":
    unittest.main()
