#!/usr/bin/env python3
"""Documents must not describe a product this repository does not have.

Five documents were written by autonomous branches in 2026-09 and told the
reader to use a 0-100 score, a `--max-score` flag, `.anti-slop.yaml` with
`strictness` keys, parallel processing and streaming mode. None of that ever
existed: the score is violations per 100 words, the flag is `--max`, the
config file carries a `rules` map only, and the linters are single-threaded
stdlib. The false texts survived four months because nothing read them.

This gate reads them. It bans the exact literals of the fiction, so a
document that reintroduces one fails here instead of in a user's build.
Paths are checked too: every `docs/*.md` link must resolve, which is how the
deleted Troubleshooting and Migration guides kept pointing at nothing.
"""

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]

SKIP_DIRS = {
    ".git",
    ".tmp",
    ".worktree-rulepacks",
    "__pycache__",
    ".pytest_cache",
    ".venv",
    "node_modules",
    "dist",
    "build",
}

# Literals that only appear in text about a product that does not exist.
FORBIDDEN = (
    "--max-score",
    "0-100 scale",
    "90-100 Excellent",
    "70-89 Good",
    "strictness and threshold",
)


def markdown_files():
    for path in ROOT.rglob("*.md"):
        # Judge by the path inside the repository: a checkout that happens to
        # live under a directory named .tmp must still be read.
        rel = path.relative_to(ROOT)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        yield path


class NoPhantomFeatures(unittest.TestCase):
    def test_no_document_names_a_flag_or_scale_that_does_not_exist(self):
        for path in markdown_files():
            text = path.read_text(encoding="utf-8")
            for literal in FORBIDDEN:
                self.assertNotIn(
                    literal,
                    text,
                    "%s tells the reader about %r, which this kit never had"
                    % (path.relative_to(ROOT).as_posix(), literal),
                )

    def test_every_link_to_a_docs_file_resolves(self):
        link = re.compile(r"\]\(([^)\s]+\.md)")
        for path in markdown_files():
            text = path.read_text(encoding="utf-8")
            for target in link.findall(text):
                if "://" in target:
                    continue
                resolved = (path.parent / target).resolve()
                self.assertTrue(
                    resolved.exists(),
                    "%s links to %s, which does not exist"
                    % (path.relative_to(ROOT).as_posix(), target),
                )


if __name__ == "__main__":
    unittest.main()
