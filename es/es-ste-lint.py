#!/usr/bin/env python3
"""
es-ste-lint - anti-slop linter for Spanish technical prose.

Score = violations per 100 words (lower is cleaner).

Usage:
    python3 es-ste-lint.py draft.md [more.md ...]
    python3 es-ste-lint.py --max 5 docs/*.md
    cat draft.md | python3 es-ste-lint.py
    python3 es-ste-lint.py --json draft.md
    python3 es-ste-lint.py --version           # rulepack id, version, target
    python3 es-ste-lint.py --explain draft.md      # per-line findings with fixes
    python3 es-ste-lint.py --breakdown draft.md    # slop vs cl components
    python3 es-ste-lint.py --only slop --max 2 draft.md

Exit codes:
    0 - every file is at or below the threshold
    1 - at least one file is above the threshold
    2 - bad arguments or unreadable file
"""

import json
import re
import sys

# rulepack identity: what these rules are, and what they were tuned against.
# calibrated = date this pack last changed; bump version with every rule change.
RULEPACK = {
    "id": "es-ste",
    "version": "2026.09",
    "calibrated": "2026-09-05",
    "target": "LLM slop baseline: RLHF assistant prose, 2024-2026",
    # external rule sources, pinned; this pack has none yet
    "sources": {},
}

CLERICAL = [
    "a efectos de",
    "en virtud de",
    "por medio de la presente",
    "en el marco de",
    "con el objeto de",
    "en el ámbito de",
]

MARKETING = [
    "innovador",
    "innovadora",
    "revolucionario",
    "revolucionaria",
    "de vanguardia",
    "solución integral",
    "de última generación",
]

AI_SLOP = [
    "en el mundo de hoy",
    "en la era digital",
    "cabe destacar",
    "es importante destacar",
    "es importante mencionar",
]

HEDGE = [
    "básicamente",
    "simplemente",
    "realmente",
    "actualmente",
]

# Technical register (mirrors the ru allowlist from issue #33): standard
# documentation nouns built on these stems are correct doc vocabulary,
# not slop. Lowercase prefix match.
TECHNICAL_STEMS = (
    "configuraci",
    "instalaci",
    "conexi",
    "sesi",
    "gesti",
    "documentaci",
    "funcionamiento",
    "autenticaci",
    "autorizaci",
    "validaci",
    "ejecuci",
    "eliminaci",
    "actualizaci",
    "migraci",
    "integraci",
    "almacenamiento",
    "procesamiento",
    "rendimiento",
)

# The slop bucket of the score split (mirrors en's SLOP_CATEGORIES): wording
# problems. Everything else is controlled-language mechanics.
SLOP_CATEGORIES = ("clerical_phrase", "marketing_language", "ai_slop", "hedge_word")

# Rule ids in _OFF are dropped from counts, findings and the gate.
# Populated by --off on the CLI and by the wrapper config in-process.
_OFF: set = set()

SUGGEST = {
    "clerical_phrase": "Use la forma directa, sin fórmula administrativa.",
    "marketing_language": "Elimine el adjetivo o dé el dato que lo prueba.",
    "ai_slop": "Elimine la frase de relleno.",
    "hedge_word": "Afirme el hecho o indique la condición.",
    "long_sentence(>20w)": "Divida en oraciones de 20 palabras o menos.",
    "long_paragraph(>6s)": "Divida en párrafos de 6 oraciones o menos.",
    "passive_voice": "Nombre al actor. Use voz activa.",
    "nominalization": "Prefiera la forma verbal.",
}


def _technical(word):
    """True if the (lowered) word is technical-register doc vocabulary."""
    w = word.lower()
    return any(w.startswith(stem) for stem in TECHNICAL_STEMS)


def lint(text):
    words = len(text.split())
    v = {}

    v["clerical_phrase"] = sum(text.lower().count(p) for p in CLERICAL)
    v["marketing_language"] = sum(text.lower().count(w) for w in MARKETING)
    v["ai_slop"] = sum(text.lower().count(p) for p in AI_SLOP)
    v["hedge_word"] = sum(text.lower().count(w) for w in HEDGE)

    sentences = re.split(r"[.!?]+", text)
    v["long_sentence(>20w)"] = sum(1 for s in sentences if len(s.split()) > 20)

    paragraphs = [p for p in text.split("\n\n") if p.strip()]
    v["long_paragraph(>6s)"] = sum(1 for p in paragraphs if len(re.split(r"[.!?]+", p)) > 6)

    v["passive_voice"] = len(
        re.findall(r"\b(es|son|fue|fueron)\s+\w+(ado|ido|ada|ida)\b", text, re.I)
    )
    v["nominalization"] = sum(
        1
        for m in re.finditer(r"\b\w+(ción|miento|aje)\b", text, re.I)
        if not _technical(m.group(0))
    )

    for rule in _OFF:
        v.pop(rule, None)

    total = sum(v.values())
    longest = max(len(s.split()) for s in sentences) if sentences else 0
    result = {
        "words": words,
        "violations": v,
        "total": total,
        "total_per100w": round(total * 100.0 / words, 2) if words > 0 else 0,
        "longest_sentence": longest,
    }

    # en-shaped extras, appended after the original keys (#271); the wrapper
    # tools' _slim picks them up automatically.
    def per100(x):
        return round(x * 100.0 / words, 2) if words > 0 else 0

    slop = sum(v.get(cat, 0) for cat in SLOP_CATEGORIES)
    result["sentences"] = len([s for s in sentences if s.strip()])
    result["per100w"] = {k: per100(x) for k, x in v.items()}
    result["slop"] = slop
    result["cl"] = total - slop
    result["slop_per100w"] = per100(slop)
    result["cl_per100w"] = per100(total - slop)
    result["longest_sentence_words"] = longest
    return result


def diagnostics(text):
    """Per-line findings: list of (line, category, match, suggestion).

    Mirrors en's --explain shape. A phrase split across two lines is
    counted by lint() but not here; on the samples the two agree.
    """
    out = []
    para_start, para_sents = None, 0
    for i, line in enumerate(text.split("\n"), 1):
        s = line.strip()
        if not s:
            if para_start is not None and para_sents > 6:
                out.append(
                    (
                        para_start,
                        "long_paragraph(>6s)",
                        f"{para_sents} sentences",
                        SUGGEST["long_paragraph(>6s)"],
                    )
                )
            para_start, para_sents = None, 0
            continue
        if para_start is None:
            para_start = i
        low = s.lower()
        for cat, plist in (
            ("clerical_phrase", CLERICAL),
            ("marketing_language", MARKETING),
            ("ai_slop", AI_SLOP),
            ("hedge_word", HEDGE),
        ):
            for ph in plist:
                for _ in range(low.count(ph)):
                    out.append((i, cat, ph, SUGGEST[cat]))
        parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", s) if p.strip()]
        para_sents += len(parts)
        for p in parts:
            w = len(p.split())
            if w > 20:
                out.append(
                    (
                        i,
                        "long_sentence(>20w)",
                        f"{w} words: " + (p[:47] + "..." if len(p) > 50 else p),
                        SUGGEST["long_sentence(>20w)"],
                    )
                )
        for m in re.finditer(r"\b(?:es|son|fue|fueron)\s+\w+(?:ado|ido|ada|ida)\b", s, re.I):
            out.append((i, "passive_voice", m.group(0), SUGGEST["passive_voice"]))
        for m in re.finditer(r"\b\w+(?:ción|miento|aje)\b", s, re.I):
            if not _technical(m.group(0)):
                out.append((i, "nominalization", m.group(0), SUGGEST["nominalization"]))
    if para_start is not None and para_sents > 6:
        out.append(
            (
                para_start,
                "long_paragraph(>6s)",
                f"{para_sents} sentences",
                SUGGEST["long_paragraph(>6s)"],
            )
        )
    out.sort(key=lambda d: (d[0], d[1]))
    return out


def select(rows, only):
    """Keep the diagnostics that belong to the component being gated (#271)."""
    rows = [row for row in rows if row[1] not in _OFF]
    if only not in ("slop", "cl"):
        return rows
    want_slop = only == "slop"
    return [row for row in rows if (row[1] in SLOP_CATEGORIES) == want_slop]


def _count_metric(result, only):
    """The number --max compares against; --only narrows it to a component."""
    if only == "slop":
        return result["slop"], result["slop_per100w"], "slop per 100 words"
    if only == "cl":
        return result["cl"], result["cl_per100w"], "cl per 100 words"
    return result["total"], result["total_per100w"], "per 100 words"


def print_version(as_json=False):
    """Rulepack version: what the rules were tuned against, and when."""
    if as_json:
        print(json.dumps({"rulepack": RULEPACK}, ensure_ascii=False, sort_keys=True))
        return 0
    print(f"rulepack: {RULEPACK['id']} {RULEPACK['version']}")
    print(f"calibrated: {RULEPACK['calibrated']}")
    print(f"target: {RULEPACK['target']}")
    return 0


def main(argv):
    if "--version" in argv:
        return print_version("--json" in argv)

    as_json, max_score = False, None
    explain, breakdown, only = False, False, None
    _OFF.clear()
    files = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--json":
            as_json = True
        elif a == "--explain":
            explain = True
        elif a == "--breakdown":
            breakdown = True
        elif a == "--only":
            i += 1
            if i >= len(argv) or argv[i] not in ("slop", "cl"):
                print("ERROR: --only needs slop or cl", file=sys.stderr)
                return 2
            only = argv[i]
        elif a.startswith("--only="):
            only = a.split("=", 1)[1]
            if only not in ("slop", "cl"):
                print(f"ERROR: unknown component {only}", file=sys.stderr)
                return 2
        elif a == "--max":
            i += 1
            if i >= len(argv):
                print("ERROR: --max needs a number", file=sys.stderr)
                return 2
            try:
                max_score = float(argv[i])
            except ValueError:
                print("ERROR: --max needs a number", file=sys.stderr)
                return 2
        elif a.startswith("--max="):
            try:
                max_score = float(a.split("=", 1)[1])
            except ValueError:
                print("ERROR: --max needs a number", file=sys.stderr)
                return 2
        elif a == "--off":
            i += 1
            if i >= len(argv):
                print("ERROR: --off needs rule names", file=sys.stderr)
                return 2
            _OFF.update(x.strip() for x in argv[i].split(",") if x.strip())
        elif a.startswith("--off="):
            _OFF.update(x.strip() for x in a.split("=", 1)[1].split(",") if x.strip())
        elif a in ("-h", "--help"):
            print(__doc__)
            return 0
        elif a.startswith("--"):
            print(f"ERROR: unknown option {a}", file=sys.stderr)
            return 2
        else:
            files.append(a)
        i += 1
    if not files:
        # No file args means the pipe form, like en: lint stdin and report it
        # as one synthetic file keyed "<stdin>" in JSON (#271).
        result = lint(sys.stdin.read())
        print(json.dumps({"<stdin>": result}, ensure_ascii=False, indent=2))
        _, metric, label = _count_metric(result, only)
        if max_score is not None and metric > max_score:
            print(
                f"FAIL <stdin>: {metric:.2f} {label} " f"is above the limit of {max_score:.2f}",
                file=sys.stderr,
            )
            return 1
        return 0
    failed = 0
    results = {}
    for filename in files:
        try:
            with open(filename, encoding="utf-8") as f:
                text = f.read()
        except OSError as exc:
            print(f"ERROR {filename}: {exc}", file=sys.stderr)
            return 2
        result = lint(text)
        count, metric, label = _count_metric(result, only)
        if as_json:
            results[filename] = result
            results[filename]["findings"] = [
                {"line": ln, "rule": cat, "match": match, "suggestion": sug}
                for ln, cat, match, sug in select(diagnostics(text), only)
            ]
        else:
            line = (
                f"{filename:30} words={result['words']:5d} total={count:4d} per100w={metric:6.2f}"
            )
            if breakdown:
                line += f" slop={result['slop']:4d} cl={result['cl']:4d}"
            if only:
                line += f" only={only}"
            print(line)
            if explain:
                for ln, cat, match, sug in select(diagnostics(text), only):
                    print(f"  L{ln:<5} {cat:22} {match!r:40} {sug}")
        if max_score is not None and metric > max_score:
            print(
                f"FAIL {filename}: {metric:.2f} {label} " f"is above the limit of {max_score:.2f}",
                file=sys.stderr,
            )
            failed += 1
    if as_json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
