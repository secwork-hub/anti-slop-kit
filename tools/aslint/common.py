"""Shared helpers for the aslint wrapper tools.

Contract for every tool in this directory:

- stdout carries exactly one JSON object, nothing else;
- exit code 0 means the run succeeded (a lint ran, a rewrite passed),
  1 means the run succeeded and the verdict is negative, 2 means bad
  arguments or unreadable input;
- no rule logic lives here. The linters stay the source of truth; the
  wrappers load them in-process and reshape the output.

Stdlib only, like the rest of the kit.
"""

from __future__ import annotations

import importlib.util
import json
import re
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
LATIN_RE = re.compile(r"[A-Za-z\u00C0-\u024F]")

# ru routes by script share, not by any single Cyrillic block: a document
# that quotes Russian terms must not send the whole file to the Russian
# linter. At or above RU_ROUTE_SHARE the document is Russian; between
# RU_WARN_SHARE and it the pick carries a warning about the embedded
# Cyrillic; below RU_WARN_SHARE the quote is treated as a term.
RU_ROUTE_SHARE = 0.5
RU_WARN_SHARE = 0.05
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

    Returns ``(lang, confidence, warning)``. A Cyrillic-majority document
    (share of letters at or above RU_ROUTE_SHARE) routes to ru with the
    share as the confidence. Otherwise en/es/de/fr are scored against their
    disjoint
    function-word markers and ranked by hit count, English winning ties. A
    non-English language wins only with at least MIN_HITS markers and THRESHOLD
    share of all markers; short or mixed text with no clear winner falls back to
    the English linter. When a foreign language showed signal but not enough to
    route, the fallback carries a warning naming that language and the --lang
    override, so the substitution is never silent.
    """
    cyr = len(CYRILLIC_RE.findall(text))
    ru_note = None
    if cyr:
        latin = len(LATIN_RE.findall(text))
        share = cyr / (cyr + latin)
        if share >= RU_ROUTE_SHARE:
            return "ru", round(share, 2), None
        if share >= RU_WARN_SHARE:
            ru_note = (
                f"embedded Cyrillic ({share:.0%} of letters) is below the "
                f"ru routing threshold of {RU_ROUTE_SHARE:.0%}; the "
                "Latin-script linters score Russian text weakly. Split the "
                "document or pass --lang ru to override."
            )

    counts = dict.fromkeys(LANG_MARKERS, 0)
    for token in WORD_RE.findall(text.lower()):
        lang = MARKER_LANG.get(token)
        if lang is not None:
            counts[lang] += 1

    total = sum(counts.values())
    if total == 0:
        # No function-word evidence (very short or code-like): default to the
        # English linter with nothing to warn about.
        return "en", 0.0, ru_note

    ranked = sorted(counts, key=lambda code: (-counts[code], 0 if code == "en" else 1))
    top = ranked[0]
    if top != "en" and counts[top] >= MIN_HITS:
        conf = counts[top] / total
        if conf >= THRESHOLD:
            return top, conf, ru_note

    en_conf = counts["en"] / total
    warning = None
    best_other = next((code for code in ranked if code != "en"), None)
    if best_other is not None and en_conf < WARN_THRESHOLD:
        warning = (
            f"language detection is not confident: found {counts[best_other]} "
            f"{best_other} marker(s), below the routing threshold, so the "
            f"English linter ran instead. Pass --lang {best_other} to override."
        )
    if ru_note:
        warning = f"{warning} {ru_note}" if warning else ru_note
    return "en", en_conf, warning


def detect_lang(text: str) -> str:
    """Pick the linter by script and function words; return just the code.

    Thin wrapper over detect_lang_with_confidence. A Cyrillic-majority
    document routes to ru; otherwise en/es/de/fr compete on markers and
    English is the fallback.
    """
    return detect_lang_with_confidence(text)[0]


# Linter modules stay loaded for the lifetime of the process: importing one
# compiles its rule tables, and a wrapper that lints a batch used to pay that
# once per file, in a fresh interpreter. The cache is keyed by language and is
# deliberately NOT written into sys.modules - a consumer monorepo may own a
# foreign top-level ``tools`` package, and a key there would resolve to the
# wrong tree (tests/test_shadow_safe_import.py).
_LINTER_MODULES: dict[str, Any] = {}


def _linter_module(lang: str) -> Any:
    """Return the linter for ``lang`` as a module, loaded at most once.

    The linters are standalone scripts with hyphens in their file names, so
    they are loaded by path the way cli.py loads rulepacks: no package import,
    no sys.modules entry, and each file still runs alone after being copied
    out of the kit.
    """
    cached = _LINTER_MODULES.get(lang)
    if cached is not None:
        return cached
    path = LINTERS.get(lang)
    if path is None:
        raise ValueError(f"unknown language: {lang}")
    spec = importlib.util.spec_from_file_location(f"aslint_{lang}", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load linter: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _LINTER_MODULES[lang] = module
    return module


def _lint_inprocess(
    lang: str, text: str, path: str = "<text>", off: list[str] | None = None
) -> Any:
    """Run one linter on one string and return its --json payload value.

    Two linter interfaces exist and both are the linters' own:

    - en/ru/es expose ``lint(text)`` for the metrics plus ``diagnostics(text)``
      and ``select(rows, only)`` for the per-line findings; their payload value
      carries no path, so ``path`` is unused there;
    - de/fr expose ``lint_text(text, path)``, which returns the whole result
      including the path key.

    The findings list is built exactly as each linter's own --json branch
    builds it, down to the key order, so the wrappers stay byte-identical to
    the CLI they replace.
    """
    module = _linter_module(lang)
    previous_off: set[str] = getattr(module, "_OFF", set())
    module._OFF = set(off or ())
    try:
        if hasattr(module, "lint"):
            result = module.lint(text)
            # Ярус серьёзности есть только у языков, где объявлена
            # карта: обёртка обязана остаться байт-в-байт равна
            # собственному --json этого линтера.
            severity_of = getattr(module, "severity_of", None)
            findings = []
            for line, rule, match, suggestion in module.select(module.diagnostics(text), None):
                finding = {"line": line, "rule": rule,
                           "match": match, "suggestion": suggestion}
                if severity_of is not None:
                    finding["severity"] = severity_of(rule)
                findings.append(finding)
            result["findings"] = findings
            return result
        return module.lint_text(text, path)
    finally:
        module._OFF = previous_off


def run_linter(lang: str, path: str, off: list[str] | None = None) -> Any:
    """Run one linter on one file, return its --json payload value.

    The linter module is loaded in-process and cached, so a batch of files
    pays the rule-table compile once instead of once per file. Read errors
    reach the caller as the OSError they are; the wrappers turn them into an
    error object instead of a traceback.
    """
    _linter_module(lang)  # resolve first: an unknown language must not touch the file
    text = Path(path).read_text(encoding="utf-8")
    return _lint_inprocess(lang, text, path, off=off)


def lint_text(
    text: str, lang: str | None = None, off: list[str] | None = None
) -> tuple[str, Any]:
    """Lint a string. Returns (lang, result).

    The linters take text, so nothing is written to disk: a linter that
    reports a path at all (de/fr) reports "<text>", and callers key results
    by their own input path.
    """
    if lang is None:
        lang = detect_lang(text)
    return lang, _lint_inprocess(lang, text, off=off)


def load_off_rules(root: str | None = None) -> list[str]:
    """Rule ids switched off by .anti-slop.yaml in ``root`` (default: cwd).

    The config is a fixed subset: a ``rules:`` mapping whose values are
    the string ``off``. Any other value is an error - a typo must not
    silently keep a rule on. Unknown rule ids are ignored: they may
    belong to a newer linter than the one running.
    """
    path = Path(root) / ".anti-slop.yaml" if root else Path.cwd() / ".anti-slop.yaml"
    if not path.is_file():
        return []
    off: list[str] = []
    in_rules = False
    for raw in path.read_text(encoding="utf-8").splitlines():
        if raw.strip() == "rules:":
            in_rules = True
            continue
        if not in_rules:
            continue
        if raw.startswith("  ") and ":" in raw:
            name, _, value = raw.strip().partition(":")
            if value.strip() != "off":
                raise ValueError(
                    f"{path}: rule {name.strip()!r} must be 'off', "
                    f"got {value.strip()!r}"
                )
            off.append(name.strip())
            continue
        if raw.strip():
            in_rules = False  # the next top-level key ends the section
    return sorted(set(off))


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


def _number_forms(token: str) -> frozenset[str]:
    """The spellings one numeric value can legitimately take.

    A rewrite that turns "1,000" into "1000", or "1.5" into "1,5", changed
    the formatting and not the fact. Comparing raw strings would bill that
    single edit twice: once as a lost token and once as an invented one.
    The forms collide on purpose ("1.5" and "15" share one), because a veto
    that fires on formatting is a veto a team switches off, and the residue
    is what a reading reviewer is for.
    """
    return frozenset(
        {
            token,
            token.replace(",", "").replace(".", ""),
            token.replace(",", "."),
            token.replace(".", ","),
        }
    )


def gained_tokens(source: str, transmitted: str) -> dict[str, list[str]]:
    """The mirror of lost_tokens: specifics the transmission added.

    A number, an underscore identifier or a URL that the source never
    carried is a claim nobody can trace back to it. That is the one kind of
    damage a deterministic check can prove without reading a sentence, so it
    belongs beside the lost tokens rather than after them. Numbers compare
    through _number_forms; the other two groups compare exactly.
    """
    src = fidelity_tokens(source)
    dst = fidelity_tokens(transmitted)
    src_forms: set[str] = set()
    for tok in src["numbers"]:
        src_forms |= _number_forms(tok)
    return {
        "numbers": [tok for tok in dst["numbers"] if not _number_forms(tok) & src_forms],
        "identifiers": [tok for tok in dst["identifiers"] if tok not in set(src["identifiers"])],
        "urls": [tok for tok in dst["urls"] if tok not in set(src["urls"])],
    }


def emit(obj: object) -> None:
    """The one way every tool in this directory writes its output."""
    print(json.dumps(obj, ensure_ascii=False, indent=2))
