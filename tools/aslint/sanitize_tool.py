"""sanitize: clean invisible and exotic characters out of a draft.

A user-facing repair tool. ``scripts/check_control_chars.py`` is a repository
gate over our own sources; it can only fail a build. This module takes a
draft the operator pasted out of a chat window and *fixes* it: zero-width
spaces, bidi overrides, tag characters, exotic spaces and noncharacters all
survive a copy-paste, none of them render, and they break grep, diffs, search
indexing and word counts.

Contract (shared with every tool in this directory, see ``common.py``):

- stdout carries exactly one JSON object and nothing else (via ``emit``);
- exit 0 = the run succeeded, 1 = it succeeded and the verdict is negative
  (report mode found something), 2 = bad arguments or unreadable input;
- standard library only: a skill directory is copied as a unit and must keep
  working after the copy, so no third-party imports are allowed here.

Two deliberate departures from the MIT design this is ported from:

1. Typography flattening (curly quotes -> straight, ellipsis -> three dots)
   is OFF by default and opt-in via ``--normalize-typography``. The Russian
   linter in this kit *requires* guillemets and treats the em dash as
   legitimate punctuation, so silently flattening typography would fight our
   own rules. Guillemets are never touched by anything, in any mode.
2. The contextual joiner test (ZWJ/ZWNJ/variation selectors) uses an explicit
   range allowlist for "plain text" instead of ``ord(ch) < 0x0300``. That old
   test classified Cyrillic, Greek, Hebrew and Arabic as non-plain, so a ZWJ
   sitting between two Russian words was never stripped. Russian is a
   first-class language here, which makes that bug unacceptable.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unicodedata
from typing import Any

try:
    from tools.aslint.common import emit
except ImportError:  # pragma: no cover - standalone copy beside common.py
    from common import emit  # type: ignore[no-redef]

# Deleted outright. None of these carry meaning in prose; they are either
# invisible formatting controls or unassigned noncharacters. The string value
# is only a fallback name for codepoints unicodedata has no name for.
DELETE: dict[int, str] = {
    0x00AD: "soft hyphen",
    0x061C: "Arabic letter mark",
    0x180E: "Mongolian vowel separator",
    0x180F: "Mongolian free variation selector",
    0x200B: "zero-width space",
    0x200E: "left-to-right mark",
    0x200F: "right-to-left mark",
    0x2060: "word joiner",
    0x2061: "function application",
    0x2062: "invisible times",
    0x2063: "invisible separator",
    0x2064: "invisible plus",
    0x2065: "reserved ignorable",
    0x3164: "Hangul filler",
    0xFEFF: "zero-width no-break space (BOM)",
    0xFFA0: "halfwidth Hangul filler",
}
DELETE.update({cp: "bidi override" for cp in range(0x202A, 0x202F)})
DELETE.update({cp: "bidi isolate" for cp in range(0x2066, 0x206A)})
DELETE.update({cp: "tag character" for cp in range(0xE0000, 0xE0080)})
DELETE.update({cp: "reserved ignorable" for cp in range(0xFFF0, 0xFFF9)})
DELETE.update({cp: "noncharacter" for cp in range(0xFDD0, 0xFDF0)})
for _plane in range(17):
    DELETE[_plane * 0x10000 + 0xFFFE] = "noncharacter"
    DELETE[_plane * 0x10000 + 0xFFFF] = "noncharacter"

# Stripped only when BOTH neighbours are plain text; next to emoji, Indic,
# Arabic, Hebrew, Thai, CJK or Hangul these are load-bearing and removing
# them corrupts the grapheme. A string boundary counts as a plain neighbour.
CONTEXTUAL: dict[int, str] = {
    0x200C: "zero-width non-joiner",
    0x200D: "zero-width joiner",
}
CONTEXTUAL.update({cp: "variation selector" for cp in range(0xFE00, 0xFE10)})
CONTEXTUAL.update({cp: "variation selector" for cp in range(0xE0100, 0xE01F0)})

# Replaced with an ordinary ASCII equivalent, always. Exotic spaces become a
# plain space; the unicode minus and the non-breaking hyphens become "-".
REPLACE: dict[int, tuple[str, str]] = {
    0x00A0: (" ", "no-break space"),
    0x202F: (" ", "narrow no-break space"),
    0x205F: (" ", "medium mathematical space"),
    0x3000: (" ", "ideographic space"),
    0x2212: ("-", "minus sign"),
    0x2010: ("-", "hyphen"),
    0x2011: ("-", "non-breaking hyphen"),
}
REPLACE.update({cp: (" ", "exotic space") for cp in range(0x2000, 0x200B)})

# Opt-in only, via --normalize-typography. OFF by default ON PURPOSE: the
# Russian linter requires guillemets and treats the em dash as legitimate, so
# flattening curly quotes and ellipses unconditionally would fight our own
# typography rules. Without the flag these are report-only (action "reported")
# and the text is left exactly as it was. Guillemets (U+00AB/U+00BB) are in no
# table here, so nothing in this module ever touches them.
TYPOGRAPHY: dict[int, tuple[str, str]] = {
    0x2018: ("'", "left single quotation mark"),
    0x2019: ("'", "right single quotation mark"),
    0x201A: ("'", "single low-9 quotation mark"),
    0x201B: ("'", "single high-reversed-9 quotation mark"),
    0x201C: ('"', "left double quotation mark"),
    0x201D: ('"', "right double quotation mark"),
    0x201E: ('"', "double low-9 quotation mark"),
    0x2032: ("'", "prime"),
    0x2033: ('"', "double prime"),
    0x2026: ("...", "horizontal ellipsis"),
}

# Reported but never changed automatically: swapping a dash is an editorial
# call about sentence structure, and the English linter already reports
# em-dash density. These stay in the text in every mode.
REPORT_ONLY: dict[int, str] = {
    0x2013: "en dash",
    0x2014: "em dash",
}

# Tab, LF and CR are structural whitespace and are always preserved.
PRESERVE = frozenset({0x09, 0x0A, 0x0D})


def _is_plain(ch: str) -> bool:
    """True when ``ch`` is ordinary text that cannot be part of a grapheme.

    An explicit range allowlist, NOT ``ord(ch) < 0x0300``: that older test made
    Cyrillic, Greek, Hebrew and Arabic "non-plain", so a ZWJ between two
    Russian words survived. Everything outside these ranges (emoji and symbols,
    Indic, Arabic, Hebrew, Thai, CJK, Hangul) counts as load-bearing.
    """
    cp = ord(ch)
    if cp in PRESERVE:
        return True
    return (
        0x0020 <= cp <= 0x007E  # ASCII letters, digits, punctuation
        or 0x00A0 <= cp <= 0x00FF  # Latin-1 letters and punctuation
        or 0x0100 <= cp <= 0x024F  # Latin Extended-A/B
        or 0x0370 <= cp <= 0x03FF  # Greek
        or 0x0400 <= cp <= 0x04FF  # Cyrillic
    )


def _removed_unconditionally(ch: str) -> bool:
    """True when ``ch`` never survives a pass, so neighbours should skip it.

    That is the DELETE table plus the Cf backstop. Contextual joiners are
    excluded: they are decided by their own neighbours, not dropped outright.
    """
    cp = ord(ch)
    if cp in DELETE:
        return True
    if cp in CONTEXTUAL:
        return False
    return unicodedata.category(ch) == "Cf"


def _resolved_plain(ch: str, normalize_typography: bool) -> bool:
    """Plain-ness of a surviving neighbour, judged by what it BECOMES.

    Judging the replacement instead of the raw codepoint is what makes
    ``clean`` idempotent: an exotic space (non-plain) turns into an ASCII space
    (plain), so a joiner next to it reaches the same verdict on the second pass
    as on the first.
    """
    cp = ord(ch)
    if cp in REPLACE:
        return True  # becomes an ASCII space or hyphen
    if normalize_typography and cp in TYPOGRAPHY:
        return True  # becomes an ASCII quote or three dots
    return _is_plain(ch)


def _strip_contextual(text: str, i: int, normalize_typography: bool) -> bool:
    """Decide whether the contextual joiner at ``i`` should be stripped.

    Stripped only when both effective neighbours are plain. Neighbours that are
    deleted outright are skipped; a string boundary counts as plain.
    """
    n = len(text)
    j = i - 1
    while j >= 0 and _removed_unconditionally(text[j]):
        j -= 1
    prev_plain = True if j < 0 else _resolved_plain(text[j], normalize_typography)
    k = i + 1
    while k < n and _removed_unconditionally(text[k]):
        k += 1
    next_plain = True if k >= n else _resolved_plain(text[k], normalize_typography)
    return prev_plain and next_plain


def _finding(line: int, offset: int, ch: str, fallback: str, action: str) -> dict[str, Any]:
    """Build one finding. ``line`` is 1-based, ``offset`` is the column."""
    return {
        "line": line,
        "offset": offset,
        "codepoint": f"U+{ord(ch):04X}",
        "name": unicodedata.name(ch, fallback),
        "category": unicodedata.category(ch),
        "action": action,
    }


def _analyze(text: str, normalize_typography: bool) -> tuple[str, list[dict[str, Any]]]:
    """One cleaning pass. Returns the cleaned text and the findings list.

    Finding offsets index the input. Pass order matters: explicit DELETE, then
    the contextual joiners, then report-only dashes, then the always-on
    replacements, then opt-in typography, and finally the Cf backstop that
    sweeps up any format control the tables above missed.
    """
    out: list[str] = []
    findings: list[dict[str, Any]] = []
    line = 1
    offset = 0
    for i, ch in enumerate(text):
        cp = ord(ch)
        if cp in PRESERVE:
            out.append(ch)
        elif cp in DELETE:
            findings.append(_finding(line, offset, ch, DELETE[cp], "removed"))
        elif cp in CONTEXTUAL:
            if _strip_contextual(text, i, normalize_typography):
                findings.append(_finding(line, offset, ch, CONTEXTUAL[cp], "removed"))
            else:
                reason = "kept: adjacent to load-bearing (non-plain) text"
                findings.append(_finding(line, offset, ch, CONTEXTUAL[cp], reason))
                out.append(ch)
        elif cp in REPORT_ONLY:
            findings.append(_finding(line, offset, ch, REPORT_ONLY[cp], "reported"))
            out.append(ch)
        elif cp in REPLACE:
            repl, desc = REPLACE[cp]
            findings.append(_finding(line, offset, ch, desc, "replaced"))
            out.append(repl)
        elif cp in TYPOGRAPHY:
            repl, desc = TYPOGRAPHY[cp]
            if normalize_typography:
                findings.append(_finding(line, offset, ch, desc, "replaced"))
                out.append(repl)
            else:
                findings.append(_finding(line, offset, ch, desc, "reported"))
                out.append(ch)
        elif unicodedata.category(ch) == "Cf":
            findings.append(_finding(line, offset, ch, "format control", "removed"))
        else:
            out.append(ch)
        if ch == "\n":
            line += 1
            offset = 0
        else:
            offset += 1
    return "".join(out), findings


def _result(path: str | None, findings: list[dict[str, Any]], fixed: bool) -> dict[str, Any]:
    """Shape the tool result dict that ``emit`` prints.

    ``clean`` means "nothing here needs repairing", not "nothing was noticed".
    A report-only finding (an em dash, a curly quote left alone) and a kept
    joiner (an emoji ZWJ doing its job) are information, and treating them as
    a negative verdict would fail the kit's own Russian samples, whose
    typography rules require the em dash.
    """
    removed = sum(1 for f in findings if f["action"] == "removed")
    repaired = any(f["action"] in ("removed", "replaced") for f in findings)
    return {
        "ok": True,
        "tool": "sanitize",
        "path": path,
        "clean": not repaired,
        "fixed": fixed,
        "invisible_removed": removed,
        "findings": findings,
    }


def scan(text: str) -> dict[str, Any]:
    """Report what is in ``text`` without mutating it. Returns the result dict."""
    _, findings = _analyze(text, False)
    return _result(None, findings, fixed=False)


def clean(text: str, normalize_typography: bool = False) -> tuple[str, list[dict[str, Any]]]:
    """Return ``(cleaned_text, findings)``.

    Idempotent: ``clean(clean(t, f)[0], f)[0] == clean(t, f)[0]``. The contextual
    joiner verdict is taken against each neighbour's replacement rather than its
    raw codepoint, so a second pass over the output reaches the same verdicts.
    """
    return _analyze(text, normalize_typography)


def _read(path: str) -> str:
    """Read a file as UTF-8, preserving its exact newline style."""
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def _atomic_write(dest: str, text: str) -> None:
    """Write ``text`` to ``dest`` atomically, preserving the newline style.

    A temp file in the destination's own directory, then ``os.replace``: a crash
    mid-write can never leave a half-written draft behind. ``newline=""`` keeps
    CRLF as CRLF and LF as LF instead of translating to the host default.
    """
    directory = os.path.dirname(os.path.abspath(dest)) or "."
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".sanitize-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        os.replace(tmp, dest)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


_USAGE = "usage: sanitize_tool.py FILE... [--fix] [-o OUT] [--normalize-typography] [--stdin]"


def main(argv: list[str]) -> int:
    """CLI entry point. Returns the process exit code."""
    files: list[str] = []
    fix = False
    out: str | None = None
    normalize_typography = False
    use_stdin = False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--fix":
            fix = True
        elif a == "--normalize-typography":
            normalize_typography = True
        elif a == "--stdin":
            use_stdin = True
        elif a in ("-o", "--output"):
            i += 1
            if i >= len(argv):
                emit({"ok": False, "tool": "sanitize", "error": "-o needs a value"})
                return 2
            out = argv[i]
        elif a in ("-h", "--help"):
            print(__doc__)
            return 0
        elif a.startswith("-") and a != "-":
            emit({"ok": False, "tool": "sanitize", "error": f"unknown option {a}"})
            return 2
        else:
            files.append(a)
        i += 1

    if use_stdin and files:
        emit({"ok": False, "tool": "sanitize", "error": "--stdin takes no file arguments"})
        return 2
    if not use_stdin and not files:
        emit({"ok": False, "tool": "sanitize", "error": _USAGE})
        return 2
    if out is not None and len(files) > 1:
        emit(
            {
                "ok": False,
                "tool": "sanitize",
                "error": "-o cannot be combined with more than one input file",
            }
        )
        return 2
    if fix and use_stdin and out is None:
        emit(
            {
                "ok": False,
                "tool": "sanitize",
                "error": "--fix on stdin needs -o OUT (stdout is reserved for the JSON result)",
            }
        )
        return 2

    inputs: list[tuple[str | None, str]] = []
    try:
        if use_stdin:
            inputs.append((None, sys.stdin.read()))
        else:
            for f in files:
                inputs.append((f, _read(f)))
    except (OSError, UnicodeDecodeError) as exc:
        emit({"ok": False, "tool": "sanitize", "error": str(exc)})
        return 2

    all_findings: list[dict[str, Any]] = []
    writes: list[tuple[str, str]] = []
    for label, text in inputs:
        cleaned, findings = clean(text, normalize_typography)
        all_findings.extend(findings)
        # -o OUT is a requested artefact and is always written. --fix is a
        # repair, so a sweep over a repository touches only what it repaired.
        if out is not None:
            writes.append((out, cleaned))
        elif fix and label is not None and cleaned != text:
            writes.append((label, cleaned))

    wrote = False
    if writes:
        try:
            for dest, text in writes:
                _atomic_write(dest, text)
            wrote = True
        except OSError as exc:
            emit({"ok": False, "tool": "sanitize", "error": str(exc)})
            return 2

    path_label = files[0] if (not use_stdin and len(files) == 1) else None
    result = _result(path_label, all_findings, fixed=wrote)
    emit(result)
    if wrote:
        return 0
    return 0 if result["clean"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
