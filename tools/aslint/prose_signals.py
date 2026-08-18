"""Advisory statistical signals of LLM prose.

Rule linters catch banned words and long sentences; they cannot see a
uniform sentence rhythm or sentences that all start the same way, the
two tells that survive a rewrite. Signal definitions ported from the
Lynote free-ai-detector heuristic (MIT).

Advisory only: values ride in the lint result under "prose_signals"
and never add to the slop total or change the exit verdict.
"""

import math
import re
from collections import Counter

WORD_RE = re.compile(r"\w+", re.UNICODE)
FENCE_RE = re.compile(r"```.*?```", re.S)
UNCLOSED_FENCE_RE = re.compile(r"```.*\Z", re.S)
INLINE_CODE_RE = re.compile(r"`[^`]*`")
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
UNCLOSED_HTML_COMMENT_RE = re.compile(r"<!--.*\Z", re.S)
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?\u2026])\s+")
# headings, list items, blockquotes, and indented code are structure, not prose
NON_PROSE_LINE_RE = re.compile(
    r"^(?: {4,}\S|\s*(?:#{1,6}\s|[-*+\u2022]\s|\d+[.)]\s|>))"
)

# ponytail: fixed thresholds, expose via --rules-style config if users need per-repo tuning
UNIFORM_RHYTHM_AT = 0.8
STARTER_REPETITION_AT = 0.3
MIN_SENTENCES = 5


def _sentences(text):
    # fences before inline code: `[^`]*` would otherwise eat the first ```
    text = FENCE_RE.sub(" ", text)
    text = UNCLOSED_FENCE_RE.sub(" ", text)
    text = INLINE_CODE_RE.sub(" ", text)
    text = HTML_COMMENT_RE.sub(" ", text)
    text = UNCLOSED_HTML_COMMENT_RE.sub(" ", text)
    out, para = [], []

    def flush():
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


def burstiness(sentence_lengths):
    """1.0 = uniform rhythm (LLM-like), 0.0 = varied (human-like)."""
    if not sentence_lengths:
        return None
    mean = sum(sentence_lengths) / len(sentence_lengths)
    var = sum((n - mean) ** 2 for n in sentence_lengths) / len(sentence_lengths)
    cv = math.sqrt(var) / mean
    return round(1.0 - min(cv / 0.75, 1.0), 3)


def starter_repetition(heads):
    """Share of sentences whose first-two-word head repeats an earlier one."""
    if not heads:
        return None
    counts = Counter(heads)
    repeats = sum(c - 1 for c in counts.values() if c > 1)
    return round(repeats / len(heads), 3)


def prose_signals(text):
    """Return {"burstiness", "starter_repetition", "advisories"}.

    Values are None below MIN_SENTENCES: short texts are easy to
    misjudge, same caveat as the upstream demo.
    """
    sents = _sentences(text)
    lengths = [max(len(WORD_RE.findall(s)), 1) for s in sents]
    heads = [tuple(WORD_RE.findall(s)[:2]) for s in sents]
    heads = [h for h in heads if len(h) == 2]

    b = burstiness(lengths) if len(lengths) >= MIN_SENTENCES else None
    sr = starter_repetition(heads) if len(heads) >= MIN_SENTENCES else None

    advisories = []
    if b is not None and b >= UNIFORM_RHYTHM_AT:
        advisories.append("uniform_rhythm")
    if sr is not None and sr >= STARTER_REPETITION_AT:
        advisories.append("repeated_sentence_heads")
    return {"burstiness": b, "starter_repetition": sr,
            "advisories": advisories}
