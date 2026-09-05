"""Advisory statistical signals of LLM prose.

Rule linters catch banned words and long sentences; they cannot see a
uniform sentence rhythm, sentences that all start the same way, or a
stack of staccato punchlines — the tells that survive a rewrite.
Rhythm/head signals ported from the Lynote free-ai-detector heuristic
(MIT); the staccato punchline pattern from the Wikipedia "Signs of AI
writing" negative-parallelism family (via mikiarlo3/ai-copywriter); the
structure layer (list ratio, em-dash density, tricolons, not-but
frames) from the Kobak et al. excess-vocabulary line of work.

Advisory only: values ride in the lint result under "prose_signals"
and never add to the slop total or change the exit verdict.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

WORD_RE = re.compile(r"\w+", re.UNICODE)
FENCE_RE = re.compile(r"```.*?```", re.S)
UNCLOSED_FENCE_RE = re.compile(r"```.*\Z", re.S)
INLINE_CODE_RE = re.compile(r"`[^`]*`")
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
UNCLOSED_HTML_COMMENT_RE = re.compile(r"<!--.*\Z", re.S)
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?\u2026])\s+")
# headings, list items, blockquotes, and indented code are structure, not prose
NON_PROSE_LINE_RE = re.compile(r"^(?: {4,}\S|\s*(?:#{1,6}\s|[-*+\u2022]\s|\d+[.)]\s|>))")
# list items alone: the share of bullets among content lines is a structure tell
LIST_ITEM_RE = re.compile(r"^\s*(?:[-*+\u2022]|\d+[.)])\s+")
# "X, Y, and Z" parallel triple and "not X, but Y" contrast frame
TRICOLON_RE = re.compile(r"\b(\w+[\w'-]*),\s+(\w+[\w'-]*),\s+(?:and|or)\s+(\w+[\w'-]*)\b")
NOT_BUT_RE = re.compile(
    r"\bnot\s+(?:just\s+|only\s+|merely\s+)?[^,.;:!?\n]{1,60}?,\s+but\b", re.IGNORECASE
)
EM_DASH = "\u2014"

# ponytail: fixed thresholds, expose via --rules-style config if users need per-repo tuning
UNIFORM_RHYTHM_AT = 0.8
STARTER_REPETITION_AT = 0.3
MIN_SENTENCES = 5
STACCATO_MAX_WORDS = 3
STACCATO_RUN_AT = 2
LIST_HEAVY_AT = 0.6
EM_DASH_PER_1000W_AT = 10.0
TRICOLON_AT = 2
NOT_BUT_AT = 2


def _clean(text: str) -> str:
    """Fences, inline code, and HTML comments out: they are not prose."""
    # fences before inline code: `[^`]*` would otherwise eat the first ```
    text = FENCE_RE.sub(" ", text)
    text = UNCLOSED_FENCE_RE.sub(" ", text)
    text = INLINE_CODE_RE.sub(" ", text)
    text = HTML_COMMENT_RE.sub(" ", text)
    text = UNCLOSED_HTML_COMMENT_RE.sub(" ", text)
    return text


def _sentences(text: str) -> list[str]:
    text = _clean(text)
    out: list[str] = []
    para: list[str] = []

    def flush() -> None:
        if para:
            out.extend(p for p in SENTENCE_SPLIT_RE.split(" ".join(para)) if p.strip())
            para.clear()

    # join hard-wrapped lines into paragraphs first: a sentence split by
    # wrapping is still one sentence for rhythm purposes
    for line in text.split("\n"):
        if not line.strip() or NON_PROSE_LINE_RE.match(line):
            flush()
            continue
        para.append(line.strip())
    flush()
    return out


def burstiness(sentence_lengths: list[int]) -> float | None:
    """1.0 = uniform rhythm (LLM-like), 0.0 = varied (human-like)."""
    if not sentence_lengths:
        return None
    mean = sum(sentence_lengths) / len(sentence_lengths)
    var = sum((n - mean) ** 2 for n in sentence_lengths) / len(sentence_lengths)
    cv = math.sqrt(var) / mean
    return round(1.0 - min(cv / 0.75, 1.0), 3)


def starter_repetition(heads: list[tuple[str, str]]) -> float | None:
    """Share of sentences whose first-two-word head repeats an earlier one."""
    if not heads:
        return None
    counts = Counter(heads)
    repeats = sum(c - 1 for c in counts.values() if c > 1)
    return round(repeats / len(heads), 3)


def staccato_punchlines(sents: list[str]) -> bool:
    """True when >= STACCATO_RUN_AT consecutive prose sentences of
    <= STACCATO_MAX_WORDS each share the same first word.

    "No prior. No nostalgia." — the negative-parallelism staccato stack
    that survives phrase-level rewrites. The repeated opener is the
    anchor: legitimate short sentences ("Post the file. Check the
    status.") vary their first word and stay clean.
    """
    run = 0
    prev_head: str | None = None
    for s in sents:
        words = WORD_RE.findall(s)
        if len(words) and len(words) <= STACCATO_MAX_WORDS:
            head = words[0].lower()
            if head == prev_head:
                run += 1
                if run >= STACCATO_RUN_AT:
                    return True
            else:
                run = 1
                prev_head = head
        else:
            run = 0
            prev_head = None
    return False


def list_ratio(text: str) -> float | None:
    """Share of list-item lines among non-empty lines; None when no lines.

    The science observation that LLM drafts lean on bullets: a document
    that is mostly list items is a structure tell, not prose.
    """
    lines = [ln for ln in _clean(text).split("\n") if ln.strip()]
    if not lines:
        return None
    items = sum(1 for ln in lines if LIST_ITEM_RE.match(ln))
    return round(items / len(lines), 3)


def em_dash_per_1000w(text: str) -> float | None:
    """Em-dash count per 1000 words in cleaned text; None when wordless."""
    cleaned = _clean(text)
    words = len(WORD_RE.findall(cleaned))
    if not words:
        return None
    return round(cleaned.count(EM_DASH) * 1000.0 / words, 3)


def tricolon_count(sents: list[str]) -> int:
    """ "X, Y, and Z" parallel triples; two in one text is a pattern."""
    return sum(len(TRICOLON_RE.findall(s)) for s in sents)


def not_but_count(sents: list[str]) -> int:
    """ "not X, but Y" contrast frames; two in one text is a pattern."""
    return sum(len(NOT_BUT_RE.findall(s)) for s in sents)


def prose_signals(text: str) -> dict[str, Any]:
    """Return {"burstiness", "starter_repetition", "staccato_punchlines",
    "list_ratio", "em_dash_per_1000w", "tricolons", "not_but_contrasts",
    "advisories"}.

    Values are None below MIN_SENTENCES: short texts are easy to
    misjudge, same caveat as the upstream demo. The structure counts
    (tricolons, not-but frames, list ratio, em-dash density) are absolute
    enough to fire on short texts too.
    """
    sents = _sentences(text)
    lengths = [max(len(WORD_RE.findall(s)), 1) for s in sents]
    heads = [tuple(WORD_RE.findall(s)[:2]) for s in sents]
    heads = [h for h in heads if len(h) == 2]

    b = burstiness(lengths) if len(lengths) >= MIN_SENTENCES else None
    sr = starter_repetition(heads) if len(heads) >= MIN_SENTENCES else None
    st = staccato_punchlines(sents) if len(sents) >= MIN_SENTENCES else None
    lr = list_ratio(text)
    ed = em_dash_per_1000w(text)
    tri = tricolon_count(sents)
    nb = not_but_count(sents)

    advisories = []
    if b is not None and b >= UNIFORM_RHYTHM_AT:
        advisories.append("uniform_rhythm")
    if sr is not None and sr >= STARTER_REPETITION_AT:
        advisories.append("repeated_sentence_heads")
    if st:
        advisories.append("staccato_punchlines")
    if lr is not None and lr >= LIST_HEAVY_AT:
        advisories.append("list_heavy")
    if ed is not None and ed >= EM_DASH_PER_1000W_AT:
        advisories.append("em_dash_heavy")
    if tri >= TRICOLON_AT:
        advisories.append("tricolons")
    if nb >= NOT_BUT_AT:
        advisories.append("not_but_contrasts")
    return {
        "burstiness": b,
        "starter_repetition": sr,
        "staccato_punchlines": st,
        "list_ratio": lr,
        "em_dash_per_1000w": ed,
        "tricolons": tri,
        "not_but_contrasts": nb,
        "advisories": advisories,
    }
