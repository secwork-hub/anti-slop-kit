"""Advisory statistical signals of LLM prose.

Rule linters catch banned words and long sentences; they cannot see a
uniform sentence rhythm, sentences that all start the same way, or a
stack of staccato punchlines — the tells that survive a rewrite.
Rhythm/head signals ported from the Lynote free-ai-detector heuristic
(MIT); the staccato punchline pattern from the Wikipedia "Signs of AI
writing" negative-parallelism family (via mikiarlo3/ai-copywriter).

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
NON_PROSE_LINE_RE = re.compile(r"^(?: {4,}\S|\s*(?:#{1,6}\s|[-*+\u2022]\s|\d+[.)]\s|>))")

# ponytail: fixed thresholds, expose via --rules-style config if users need per-repo tuning
UNIFORM_RHYTHM_AT = 0.8
STARTER_REPETITION_AT = 0.3
MIN_SENTENCES = 5
STACCATO_MAX_WORDS = 3
STACCATO_RUN_AT = 2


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


def staccato_punchlines(sents):
    """True when >= STACCATO_RUN_AT consecutive prose sentences of
    <= STACCATO_MAX_WORDS each share the same first word.

    "No prior. No nostalgia." — the negative-parallelism staccato stack
    that survives phrase-level rewrites. The repeated opener is the
    anchor: legitimate short sentences ("Post the file. Check the
    status.") vary their first word and stay clean.
    """
    run = 0
    prev_head = None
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


def prose_signals(text):
    """Return {"burstiness", "starter_repetition", "staccato_punchlines",
    "advisories"}.

    Values are None below MIN_SENTENCES: short texts are easy to
    misjudge, same caveat as the upstream demo.
    """
    sents = _sentences(text)
    lengths = [max(len(WORD_RE.findall(s)), 1) for s in sents]
    heads = [tuple(WORD_RE.findall(s)[:2]) for s in sents]
    heads = [h for h in heads if len(h) == 2]

    b = burstiness(lengths) if len(lengths) >= MIN_SENTENCES else None
    sr = starter_repetition(heads) if len(heads) >= MIN_SENTENCES else None
    st = staccato_punchlines(sents) if len(sents) >= MIN_SENTENCES else None

    advisories = []
    if b is not None and b >= UNIFORM_RHYTHM_AT:
        advisories.append("uniform_rhythm")
    if sr is not None and sr >= STARTER_REPETITION_AT:
        advisories.append("repeated_sentence_heads")
    if st:
        advisories.append("staccato_punchlines")
    return {
        "burstiness": b,
        "starter_repetition": sr,
        "staccato_punchlines": st,
        "advisories": advisories,
    }
