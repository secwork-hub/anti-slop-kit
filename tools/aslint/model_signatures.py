"""Advisory per-model slop signatures.

W2.2 of the 2026-09 science plan: docs/llm-slop-signatures.md turned
into measurable profiles. The stylometry thesis behind it: model
fingerprints are structural as much as lexical, so a profile combines
word/phrase patterns with the rhythm signals from prose_signals.

Profiles are advisory metadata: they ride in the lint result under
"model_signatures", never add to the slop total, and never change the
exit verdict. A "consistent" verdict means the text carries enough of
the model's signature to be worth a human look - it is attribution
evidence, not proof.

Sources are community-reported unless the pattern says "measured";
calibration dates pin how fresh each pattern is. First profile:
Claude 4.x (qualifier stacks, meta-commentary, both-sidesism, even
rhythm) - the most formalizable set in the signature doc.
"""

from __future__ import annotations

import re
from typing import Any

try:  # package import (tests, harness registry) or direct script run
    from tools.aslint.prose_signals import (
        UNIFORM_RHYTHM_AT,
        _sentences,
        prose_signals,
    )
except ImportError:
    from prose_signals import (  # type: ignore[no-redef]
        UNIFORM_RHYTHM_AT,
        _sentences,
        prose_signals,
    )

# --- Claude 4.x lexical material (community-reported, 2026-08-28) ---
# concession hedges stacked before the verb; disjoint from META_COMMENTARY
QUALIFIERS = (
    "while there are",
    "certainly",
    "generally",
    "arguably",
    "admittedly",
    "to be fair",
    "in fairness",
    "granted",
    "that said",
    "of course",
    "to some extent",
    "in many cases",
    "it is true that",
    "it's true that",
    "worth considering",
    "it is worth considering",
)
META_COMMENTARY = (
    "i should note",
    "i should mention",
    "i would note",
    "i'd note",
    "it's worth mentioning",
    "it is worth mentioning",
    "it's worth noting",
    "it is worth noting",
    "worth keeping in mind",
    "to be clear",
    "let me be clear",
    "it bears noting",
    "it bears repeating",
    "i want to be transparent",
)
BOTH_SIDES = (
    "on the one hand",
    "on the other hand",
    "valid arguments on both sides",
    "arguments on both sides",
    "both sides of the argument",
    "somewhere in between",
    "it depends on the context",
    "depends on the context",
    "the right answer depends",
    "there is no one-size-fits-all",
)

# matched pattern count at which a profile verdict flips to "consistent"
CONSISTENT_AT = 3

PROFILES: dict[str, dict[str, Any]] = {
    "claude-4": {
        "label": "Claude 4.x",
        "calibrated": "2026-08-28",
        "source": "docs/llm-slop-signatures.md",
        "patterns": (
            {
                "id": "qualifier_stack",
                "kind": "lexical",
                "source": "community-reported",
                "calibrated": "2026-08-28",
                "description": "several concession hedges stacked before the point",
                "threshold": 2,
            },
            {
                "id": "meta_commentary",
                "kind": "lexical",
                "source": "community-reported",
                "calibrated": "2026-08-28",
                "description": "the narrator steps out to talk about the saying",
                "threshold": 2,
            },
            {
                "id": "both_sidesism",
                "kind": "lexical",
                "source": "community-reported",
                "calibrated": "2026-08-28",
                "description": "both-sides framing with a non-committal exit",
                "threshold": 2,
            },
            {
                "id": "even_rhythm",
                "kind": "structural",
                "source": "community-reported",
                "calibrated": "2026-08-28",
                "description": "uniform sentence rhythm, no human short/long mix",
                "threshold": UNIFORM_RHYTHM_AT,
            },
        ),
    }
}

_QUALIFIER_RE = re.compile(
    r"\b(" + "|".join(re.escape(q) for q in sorted(QUALIFIERS, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)
_META_RE = re.compile(
    r"\b("
    + "|".join(re.escape(m) for m in sorted(META_COMMENTARY, key=len, reverse=True))
    + r")\b",
    re.IGNORECASE,
)
_BOTH_SIDES_RE = re.compile(
    r"\b(" + "|".join(re.escape(b) for b in sorted(BOTH_SIDES, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)


def qualifier_stack_sentences(text: str) -> list[str]:
    """Sentences carrying >= 2 distinct concession hedges each."""
    out: list[str] = []
    for sent in _sentences(text):
        found = {m.group(0).lower() for m in _QUALIFIER_RE.finditer(sent)}
        if len(found) >= 2:
            out.append(sent)
    return out


def meta_commentary_hits(text: str) -> list[str]:
    """Occurrences of narrator meta-commentary phrases."""
    return [m.group(0).lower() for m in _META_RE.finditer(text)]


def both_sides_markers(text: str) -> list[str]:
    """Distinct both-sides / non-committal markers present."""
    return sorted({m.group(0).lower() for m in _BOTH_SIDES_RE.finditer(text)})


def _pattern_report(
    pattern: dict[str, Any], text: str, prose: dict[str, Any] | None
) -> tuple[int | float, bool, dict[str, Any]]:
    """Measure one pattern; return (count, matched, extra)."""
    pid = pattern["id"]
    if pid == "qualifier_stack":
        hits = qualifier_stack_sentences(text)
        return len(hits), len(hits) >= pattern["threshold"], {"sentences": len(hits)}
    if pid == "meta_commentary":
        hits = meta_commentary_hits(text)
        return len(hits), len(hits) >= pattern["threshold"], {}
    if pid == "both_sidesism":
        markers = both_sides_markers(text)
        return len(markers), len(markers) >= pattern["threshold"], {}
    if pid == "even_rhythm":
        burst = prose["burstiness"] if prose else prose_signals(text)["burstiness"]
        if burst is None:
            return 0, False, {"burstiness": None}
        value = round(burst, 3)
        return value, burst >= pattern["threshold"], {"burstiness": value}
    raise ValueError(f"unknown pattern id: {pid}")


def profile_report(
    text: str, profile_id: str = "claude-4", prose: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Measure one profile against the text.

    Returns {"profile", "label", "calibrated", "patterns", "matched",
    "verdict"}; verdict is "consistent" at >= CONSISTENT_AT matched
    patterns, else "no match".
    """
    if profile_id not in PROFILES:
        raise ValueError(f"unknown profile: {profile_id}")
    spec = PROFILES[profile_id]
    patterns: dict[str, Any] = {}
    matched = 0
    for pattern in spec["patterns"]:
        count, hit, extra = _pattern_report(pattern, text, prose)
        if hit:
            matched += 1
        entry = {
            "kind": pattern["kind"],
            "source": pattern["source"],
            "calibrated": pattern["calibrated"],
            "count": count,
            "matched": hit,
        }
        entry.update(extra)
        patterns[pattern["id"]] = entry
    return {
        "profile": profile_id,
        "label": spec["label"],
        "calibrated": spec["calibrated"],
        "patterns": patterns,
        "matched": matched,
        "verdict": "consistent" if matched >= CONSISTENT_AT else "no match",
    }


def model_signatures(
    text: str, profile_ids: list[str] | None = None, prose: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Measure all (or the given) profiles; advisory, never in totals."""
    ids = profile_ids or sorted(PROFILES)
    return {pid: profile_report(text, pid, prose) for pid in ids}
