"""Shared helpers for the aslint wrapper tools.

Contract for every tool in this directory:

- stdout carries exactly one JSON object, nothing else;
- exit code 0 means the run succeeded (a lint ran, a rewrite passed),
  1 means the run succeeded and the verdict is negative, 2 means bad
  arguments or unreadable input;
- no rule logic lives here. The linters stay the source of truth; the
  wrappers call them as subprocesses and reshape the output.

Stdlib only, like the rest of the kit.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

KIT_ROOT = Path(__file__).resolve().parents[2]
LINTERS = {
    "de": KIT_ROOT / "de" / "de-ste-lint.py",
    "en": KIT_ROOT / "en" / "ste-lint.py",
    "es": KIT_ROOT / "es" / "es-ste-lint.py",
    "fr": KIT_ROOT / "fr" / "fr-ste-lint.py",
    "ru": KIT_ROOT / "ru" / "ru-ste-lint.py",
}

CYRILLIC_RE = re.compile(r"[\u0400-\u04FF]")
NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*")
IDENTIFIER_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
URL_RE = re.compile(r"https?://[^\s)>\"']+")
# Maximal runs of letters (no digits, no underscore): the tokens the language
# detector scores. Unicode-aware, so "está", "für" and "très" stay whole.
WORD_RE = re.compile(r"[^\W\d_]+")

# Function-word markers for auto-detection, one disjoint set per Latin-script
# language. Every token here is high-frequency in its own language and is not a
# standalone word in the others, so a hit is unambiguous evidence for exactly
# one language (ru is decided by script, not markers, and is absent here).
# Ambiguous cognates are excluded on purpose: en "a"/"in"/"on"/"no"/"plus",
# es/fr "de"/"en", de/fr "des", es "que"/"son"/"entre"/"le"/"les", de "war".
# A false marker costs more than a missing one. Disjointness is asserted in
# tests/test_common.py so a future edit cannot silently make a token ambiguous.
LANG_MARKERS = {
    "en": frozenset({
        "the", "and", "of", "is", "are", "was", "were", "that", "this",
        "with", "for", "from", "have", "has", "will", "would", "can",
        "should", "their", "there", "which", "when", "where", "been",
        "being", "into", "over", "after", "before", "than", "then",
    }),
    "es": frozenset({
        "el", "los", "las", "una", "unos", "unas", "está", "están", "más",
        "porque", "pero", "como", "este", "esta", "estos", "cuando",
        "donde", "muy", "ser", "para", "por", "con", "sobre", "cada",
        "otro", "otra", "del", "al", "lo", "su", "sus",
    }),
    "de": frozenset({
        "der", "die", "das", "und", "ist", "sind", "nicht", "für", "mit",
        "auf", "aus", "bei", "nach", "über", "unter", "vor", "wird",
        "werden", "kann", "muss", "haben", "hat", "ein", "eine", "einen",
        "dieser", "diese", "welche", "wenn", "auch", "noch", "nur", "zum",
        "zur", "dem", "den",
    }),
    "fr": frozenset({
        "le", "les", "une", "est", "sont", "dans", "pour", "avec", "sur",
        "par", "très", "quand", "où", "être", "avoir", "fait", "cette",
        "ces", "tout", "tous", "peut", "doit", "il", "elle", "nous",
        "vous", "ils", "aux", "du", "au", "ce", "cet", "comme", "mais",
        "donc", "sans", "chez",
    }),
}
# Reverse index token -> language. Safe because the sets above are disjoint.
MARKER_LANG = {tok: lang for lang, toks in LANG_MARKERS.items() for tok in toks}

# A non-English language routes only on at least MIN_HITS markers holding at
# least THRESHOLD of all marker hits; below that the English linter runs and,
# if a foreign language still showed signal, WARN_THRESHOLD decides whether the
# fallback carries an explicit warning instead of passing silently.
MIN_HITS = 3
THRESHOLD = 0.5
WARN_THRESHOLD = 0.6


def detect_lang_with_confidence(text: str) -> tuple[str, float, str | None]:
    """Pick the linter and say how sure the pick is.

    Returns ``(lang, confidence, warning)``. Any Cyrillic block routes to ru at
    confidence 1.0. Otherwise en/es/de/fr are scored against their disjoint
    function-word markers and ranked by hit count, English winning ties. A
    non-English language wins only with at least MIN_HITS markers and THRESHOLD
    share of all markers; short or mixed text with no clear winner falls back to
    the English linter. When a foreign language showed signal but not enough to
    route, the fallback carries a warning naming that language and the --lang
    override, so the substitution is never silent.
    """
    if CYRILLIC_RE.search(text):
        return "ru", 1.0, None

    counts = {lang: 0 for lang in LANG_MARKERS}
    for token in WORD_RE.findall(text.lower()):
        lang = MARKER_LANG.get(token)
        if lang is not None:
            counts[lang] += 1

    total = sum(counts.values())
    if total == 0:
        # No function-word evidence (very short or code-like): default to the
        # English linter with nothing to warn about.
        return "en", 0.0, None

    ranked = sorted(counts, key=lambda code: (-counts[code], 0 if code == "en" else 1))
    top = ranked[0]
    if top != "en" and counts[top] >= MIN_HITS:
        conf = counts[top] / total
        if conf >= THRESHOLD:
            return top, conf, None

    en_conf = counts["en"] / total
    best_other = next((code for code in ranked if code != "en"), None)
    if best_other is not None and en_conf < WARN_THRESHOLD:
        warning = (
            f"language detection is not confident: found {counts[best_other]} "
            f"{best_other} marker(s), below the routing threshold, so the "
            f"English linter ran instead. Pass --lang {best_other} to override."
        )
        return "en", en_conf, warning
    return "en", en_conf, None


def detect_lang(text: str) -> str:
    """Pick the linter by script and function words; return just the code.

    Thin wrapper over detect_lang_with_confidence. Cyrillic routes to ru;
    otherwise en/es/de/fr compete on markers and English is the fallback.
    """
    return detect_lang_with_confidence(text)[0]


def run_linter(lang: str, path: str) -> Any:
    """Run one linter on one file, return its parsed --json payload.

    The wrappers never pass --max, so the linter exits 0 here. A
    non-zero exit means the linter itself failed, which the caller
    reports as an error object instead of a traceback.
    """
    linter = LINTERS.get(lang)
    if linter is None:
        raise ValueError(f"unknown language: {lang}")
    proc = subprocess.run(
        [sys.executable, str(linter), "--json", str(path)],
        capture_output=True,
        text=True,
        cwd=str(KIT_ROOT),
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"linter exited {proc.returncode}")
    payload = json.loads(proc.stdout)
    return next(iter(payload.values()))


def lint_text(text: str, lang: str | None = None) -> tuple[str, Any]:
    """Lint a string. Returns (lang, result).

    The linter reads files, so the text goes through a temp file.
    The name of the temp file never reaches the output: callers key
    results by their own input path or by "<text>".
    """
    if lang is None:
        lang = detect_lang(text)
    suffix = ".ru.md" if lang == "ru" else ".md"
    fd, tmp = tempfile.mkstemp(suffix=suffix, prefix="aslint-", text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        return lang, run_linter(lang, tmp)
    finally:
        os.unlink(tmp)


def fidelity_tokens(text: str) -> dict[str, list[str]]:
    """Extract the bits that must survive any rewrite or hop.

    A lost token from any of these groups is information loss, not
    style: neither a human nor a robot can re-derive it from prose.
    Returns a dict with sorted unique lists: numbers (counts, offsets,
    versions), identifiers (tokens with an underscore: config keys,
    function names, env vars), and URLs.
    """
    urls = set()
    for m in URL_RE.finditer(text):
        urls.add(m.group(0).rstrip(".,;:!?"))
    rest = URL_RE.sub(" ", text)
    numbers = sorted(set(NUMBER_RE.findall(rest)))
    identifiers = sorted({tok for tok in IDENTIFIER_RE.findall(rest) if "_" in tok})
    return {"numbers": numbers, "identifiers": identifiers, "urls": sorted(urls)}


def lost_tokens(source: str, transmitted: str) -> dict[str, list[str]]:
    """Diff the fidelity groups. Returns groups -> missing list."""
    src = fidelity_tokens(source)
    dst = fidelity_tokens(transmitted)
    return {
        group: [tok for tok in src[group] if tok not in set(dst[group])]
        for group in ("numbers", "identifiers", "urls")
    }


def emit(obj: object) -> None:
    """The one way every tool in this directory writes its output."""
    print(json.dumps(obj, ensure_ascii=False, indent=2))
