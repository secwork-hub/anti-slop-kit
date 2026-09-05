"""Shared markdown-structure and code-comment checks for the linters.

Extracted from en/ste-lint.py and ru/ru-ste-lint.py (W5.3 of the
2026-09 plan): the two copies were structurally identical, differing
only in message strings and comment-detection regexes. The engine
lives here once; each language passes its messages and patterns as
data, so a fix to the checks propagates to every language at once.

The message values are str.format templates with the same fields the
original f-strings used; rendered output is byte-identical to the
pre-extraction linters (verified against golden captures).

These checks are advisory utilities (used by the linters' test suites
and available for tooling); they do not feed the slop total.
"""

from __future__ import annotations

import re
from typing import Any

# TODO/FIXME markers are language-neutral; one list serves every locale.
TODO_PATTERNS = [
    r"#\s*TODO\b",
    r"#\s*FIXME\b",
    r"//\s*TODO\b",
    r"//\s*FIXME\b",
]


class MarkdownStructureAnalyzer:
    """Analyzes markdown document structure for quality issues.

    msgs keys: heading_jump, section_long, section_short,
    section_long_final, code_no_lang, long_list, long_list_end,
    list_starts - each a str.format template.
    """

    def __init__(self, msgs: dict[str, str]) -> None:
        self.msgs = msgs
        self.violations: list[dict[str, Any]] = []

    def analyze(self, lines: list[str]) -> list[dict[str, Any]]:
        """Run all markdown structure checks."""
        self.check_heading_hierarchy(lines)
        self.check_section_lengths(lines)
        self.check_code_blocks(lines)
        self.check_list_abuse(lines)
        return self.violations

    def check_heading_hierarchy(self, lines: list[str]) -> None:
        """Check that heading levels don't skip (e.g., H1 -> H3)."""
        prev_level = 0
        for i, line in enumerate(lines, 1):
            if line.startswith("#"):
                level = len(line.split()[0])
                if prev_level > 0 and level > prev_level + 1:
                    self.violations.append(
                        {
                            "rule": "md_heading_skip",
                            "desc": self.msgs["heading_jump"].format(
                                prev_level=prev_level, level=level
                            ),
                            "line": i,
                            "text": line.strip()[:60],
                        }
                    )
                prev_level = level

    def check_section_lengths(self, lines: list[str]) -> None:
        """Check for sections that are too long (>30 lines) or too short (<2 lines)."""
        section_start = 0
        section_heading: str | None = None

        for i, line in enumerate(lines, 1):
            if line.startswith("#"):
                # Check previous section
                if section_heading and section_start > 0:
                    length = i - section_start - 1
                    if length > 30:
                        self.violations.append(
                            {
                                "rule": "md_section_too_long",
                                "desc": self.msgs["section_long"].format(length=length),
                                "line": section_start,
                                "text": section_heading.strip()[:60],
                            }
                        )
                    elif length < 2 and length > 0:
                        self.violations.append(
                            {
                                "rule": "md_section_too_short",
                                "desc": self.msgs["section_short"].format(length=length),
                                "line": section_start,
                                "text": section_heading.strip()[:60],
                            }
                        )

                section_start = i
                section_heading = line

        # Check last section
        if section_heading and section_start > 0:
            length = len(lines) - section_start
            if length > 30:
                self.violations.append(
                    {
                        "rule": "md_section_too_long",
                        "desc": self.msgs["section_long_final"].format(length=length),
                        "line": section_start,
                        "text": section_heading.strip()[:60],
                    }
                )

    def check_code_blocks(self, lines: list[str]) -> None:
        """Check that code blocks specify language."""
        in_code_block = False

        for i, line in enumerate(lines, 1):
            if line.strip().startswith("\x60\x60\x60"):  # hex for backticks
                if not in_code_block:
                    # Opening fence
                    in_code_block = True
                    # Check if language is specified
                    fence = line.strip()
                    if len(fence) == 3 or fence.endswith(" "):
                        self.violations.append(
                            {
                                "rule": "md_code_no_lang",
                                "desc": self.msgs["code_no_lang"],
                                "line": i,
                                "text": line.strip(),
                            }
                        )
                else:
                    # Closing fence
                    in_code_block = False

    def check_list_abuse(self, lines: list[str]) -> None:
        """Detect excessive list usage (>5 consecutive list items)."""
        list_count = 0
        list_start = 0

        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            if stripped.startswith("-") or stripped.startswith("*") or stripped.startswith("+"):
                if list_count == 0:
                    list_start = i
                list_count += 1
            else:
                if list_count > 5:
                    self.violations.append(
                        {
                            "rule": "md_list_abuse",
                            "desc": self.msgs["long_list"].format(list_count=list_count),
                            "line": list_start,
                            "text": self.msgs["list_starts"],
                        }
                    )
                list_count = 0

        # Check if document ends with long list
        if list_count > 5:
            self.violations.append(
                {
                    "rule": "md_list_abuse",
                    "desc": self.msgs["long_list_end"].format(list_count=list_count),
                    "line": list_start,
                    "text": self.msgs["list_starts"],
                }
            )


class CodeCommentAnalyzer:
    """Analyzes code comments for quality issues.

    msgs keys: low_ratio, high_ratio, ratio_text, todo, what_not_why -
    str.format templates. obvious_patterns is a list of
    (regex, label) pairs; what_patterns a list of regexes.
    """

    def __init__(
        self,
        msgs: dict[str, str],
        obvious_patterns: list[tuple[str, str]],
        what_patterns: list[str],
    ) -> None:
        self.msgs = msgs
        self.obvious_patterns = obvious_patterns
        self.what_patterns = what_patterns
        self.violations: list[dict[str, Any]] = []

    def analyze(self, lines: list[str]) -> list[dict[str, Any]]:
        """Run all code comment checks."""
        self.check_comment_density(lines)
        self.check_obvious_comments(lines)
        self.check_todo_in_comments(lines)
        self.check_what_vs_why(lines)
        return self.violations

    def check_comment_density(self, lines: list[str]) -> None:
        """Check comment-to-code ratio."""
        code_lines = 0
        comment_lines = 0

        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue
            # Python comments
            if stripped.startswith("#"):
                comment_lines += 1
            # C-style comments
            elif stripped.startswith("//") or stripped.startswith("/*"):
                comment_lines += 1
            else:
                code_lines += 1

        if code_lines == 0:
            return

        ratio = comment_lines / code_lines

        # Very low ratio (<5%) suggests no documentation
        if ratio < 0.05 and code_lines > 20:
            self.violations.append(
                {
                    "rule": "code_low_comment_ratio",
                    "desc": self.msgs["low_ratio"].format(ratio=ratio, code_lines=code_lines),
                    "line": 0,
                    "text": self.msgs["ratio_text"].format(
                        comment_lines=comment_lines, code_lines=code_lines
                    ),
                }
            )

        # Very high ratio (>80%) suggests mostly comments
        if ratio > 0.80 and comment_lines > 10:
            self.violations.append(
                {
                    "rule": "code_high_comment_ratio",
                    "desc": self.msgs["high_ratio"].format(ratio=ratio),
                    "line": 0,
                    "text": self.msgs["ratio_text"].format(
                        comment_lines=comment_lines, code_lines=code_lines
                    ),
                }
            )

    def check_obvious_comments(self, lines: list[str]) -> None:
        """Detect comments that just restate the code."""
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            for pattern, desc in self.obvious_patterns:
                if re.search(pattern, stripped, re.IGNORECASE):
                    self.violations.append(
                        {
                            "rule": "code_obvious_comment",
                            "desc": desc,
                            "line": i,
                            "text": stripped[:60],
                        }
                    )

    def check_todo_in_comments(self, lines: list[str]) -> None:
        """Detect TODO comments that should be tracked differently."""
        for i, line in enumerate(lines, 1):
            for pattern in TODO_PATTERNS:
                if re.search(pattern, line, re.IGNORECASE):
                    self.violations.append(
                        {
                            "rule": "code_todo_comment",
                            "desc": self.msgs["todo"],
                            "line": i,
                            "text": line.strip()[:60],
                        }
                    )

    def check_what_vs_why(self, lines: list[str]) -> None:
        """Detect comments that explain WHAT instead of WHY."""
        for i, line in enumerate(lines, 1):
            for pattern in self.what_patterns:
                if re.search(pattern, line, re.IGNORECASE):
                    self.violations.append(
                        {
                            "rule": "code_what_not_why",
                            "desc": self.msgs["what_not_why"],
                            "line": i,
                            "text": line.strip()[:60],
                        }
                    )
