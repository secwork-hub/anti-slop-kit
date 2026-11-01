#!/usr/bin/env python3
"""
ste-lint - anti-slop linter for English technical prose.

Score = violations per 100 words (lower is cleaner).
Basis: ASD-STE100 mechanics (sentence length, active voice, one word per
meaning) plus common LLM slop markers.

Usage:
    python3 ste-lint.py draft.md [more.md ...]
    python3 ste-lint.py --max 5 docs/*.md      # exit 1 if a file scores above 5
    python3 ste-lint.py --max-severity minor docs/*.md   # exit 1 on any finding above minor
    cat draft.md | python3 ste-lint.py
    python3 ste-lint.py --json draft.md
    python3 ste-lint.py --version           # rulepack id, version, target
    python3 ste-lint.py --explain draft.md     # per-line findings with fixes
    python3 ste-lint.py --excess draft.md      # advisory Kobak excess vocabulary, never in the score
    python3 ste-lint.py --format github --max 5 docs/*.md   # CI annotations

Exit codes:
    0 - every file is at or below the threshold (or no threshold was given)
    1 - at least one file is above the threshold, or carries a finding above
        the tier --max-severity tolerates
    2 - bad arguments or unreadable file

Two gates, two questions. --max is a rate over the whole text; it cannot see
one disqualifying finding in a long document. --max-severity is a veto on a
single finding, whatever the rate says. Use both in CI.

To exclude a region from the score, wrap it:
    <!-- anti-slop: off -->
    ... text the linter must ignore ...
    <!-- anti-slop: on -->

This file is standalone on purpose. A skill directory is copied as a unit,
so the linter must not import anything outside the standard library.
"""

import glob
import importlib.util
import json
import os
import re
import sys
from typing import TYPE_CHECKING


def _load_doc_checks():
    """The shared markdown/code-comment engine, loaded shadow-safely.

    The package import comes first (repo layout). But a consumer
    monorepo can carry its own top-level `tools` package: `tools.aslint`
    then resolves to theirs and dies, and the sys.modules cache makes a
    plain sys.path retry useless. The fallback loads the engine by file
    path - a flat sibling first (a vendored copy next to this file),
    then the repo layout - without touching sys.path, so the consumer's
    own imports are never poisoned back. A pre-seeded
    sys.modules["anti_slop_doc_checks"] is honored as the shared copy.
    """
    shared = sys.modules.get("anti_slop_doc_checks")
    if shared is not None:
        return shared
    try:
        from tools.aslint import doc_checks
    except ImportError:
        doc_checks = None
    if doc_checks is not None and hasattr(doc_checks, "MarkdownStructureAnalyzer"):
        return doc_checks
    # realpath, not abspath: a vendored or upstream copy can reach the linter through a
    # symlink, and abspath keeps the link path, so the engine beside the REAL file was
    # never found and the linter refused to start (measured 2026-11-02).
    here = os.path.dirname(os.path.realpath(__file__))
    candidates = [os.path.join(here, "doc_checks.py")]
    # Repo layout: the engine sits one level up (en/ -> ../tools/aslint). A vendored
    # tree that reaches the linter through a symlink resolves `here` to the root, where
    # the engine is directly under tools/aslint. Both spellings, cheapest first.
    for base in (here, os.path.dirname(here)):
        candidates.append(os.path.join(base, "tools", "aslint", "doc_checks.py"))
    for candidate in candidates:
        if not os.path.isfile(candidate):
            continue
        spec = importlib.util.spec_from_file_location("anti_slop_doc_checks", candidate)
        if spec is None or spec.loader is None:
            continue
        module = importlib.util.module_from_spec(spec)
        sys.modules["anti_slop_doc_checks"] = module
        spec.loader.exec_module(module)
        return module
    raise ImportError("doc_checks.py not found beside the linter or under tools/aslint/")


if TYPE_CHECKING:  # static checkers: the engine as a plain import
    from tools.aslint.doc_checks import (
        CodeCommentAnalyzer as _CodeCommentAnalyzerBase,
    )
    from tools.aslint.doc_checks import (
        MarkdownStructureAnalyzer as _MarkdownStructureAnalyzerBase,
    )
else:  # runtime: the shadow-safe load above
    _doc_checks = _load_doc_checks()
    _CodeCommentAnalyzerBase = _doc_checks.CodeCommentAnalyzer
    _MarkdownStructureAnalyzerBase = _doc_checks.MarkdownStructureAnalyzer

# rulepack identity: what these rules are, and what they were tuned against.
# calibrated = date this pack last changed; bump version with every rule change.
RULEPACK = {
    "id": "en-ste",
    "version": "2026.09",
    "calibrated": "2026-09-21",
    "target": "LLM slop baseline: RLHF assistant prose, 2024-2026",
    # sources: filled in after the excess-vocab block below - the pin
    # lives exactly once, in EXCESS_VOCAB_SOURCE
    "sources": {},
}

BANNED = [
    "utilize",
    "utilise",
    "utilization",
    "leverage",
    "leveraging",
    "facilitate",
    "facilitates",
    "commence",
    "terminate",
    "endeavor",
    "endeavour",
    "ascertain",
    "aforementioned",
    "heretofore",
    "thereof",
    "herein",
    "whilst",
    "amongst",
    "in order to",
    "due to the fact that",
    "for the purpose of",
    "in the event that",
    "at this point in time",
    "prior to",
    "subsequent to",
    "with regard to",
    "in terms of",
    "a number of",
    "the vast majority of",
    "it should be noted that",
    "it is important to note",
    "it's important to note",
    "it is worth noting",
    "needless to say",
    "utilizes",
    "utilized",
    "utilising",
    "utilised",
    "leverages",
    "leveraged",
    "delve",
    "delves",
    "delved",
    "delving",
    "harness",
    "harnesses",
    "harnessing",
    "showcase",
    "showcases",
    "showcasing",
    "unlock",
    "unlocks",
    "unlocking",
    "elevate",
    "elevates",
    "elevating",
    "empower",
    "empowers",
    "empowering",
    "embark",
    "embarks",
    "embarking",
]

MARKETING = [
    "seamless",
    "seamlessly",
    "robust",
    "powerful",
    "cutting-edge",
    "state-of-the-art",
    "effortless",
    "effortlessly",
    "world-class",
    "next-generation",
    "next-gen",
    "revolutionary",
    "groundbreaking",
    "game-changing",
    "game changer",
    "best-in-class",
    "industry-leading",
    "unparalleled",
    "unlock the power",
    "supercharge",
    "blazing fast",
    "comprehensive solution",
    "holistic approach",
    "rich set of features",
    "comprehensive",
    "plethora",
    "myriad",
    "renowned",
    "meticulous",
    "meticulously",
    "invaluable",
    "vibrant",
    "fast-paced",
    "ever-evolving",
    "boasts",
]

AI_SLOP = [
    "let's dive in",
    "let us dive in",
    "dive deep",
    "deep dive into",
    "in today's fast-paced world",
    "in the ever-evolving landscape",
    "in the world of",
    "great question",
    "i hope this helps",
    "hope that helps",
    "at the end of the day",
    "the bottom line is",
    "when it comes to",
    "it's not just",
    "it is not just",
    "more than just",
    "navigating the complexities",
    "delve into",
    "tapestry",
    "testament to",
    "in conclusion,",
    "to sum up,",
    "in today's world",
    "at its core",
    "look no further",
    "navigate the landscape",
    "navigating the landscape",
    "it's worth noting",
    "it is worth mentioning",
    "was added to replace",
]

HEDGE = [
    "maybe",
    "perhaps",
    "arguably",
    "generally speaking",
    "in most cases",
    "typically",
    "tends to",
    "somewhat",
    "fairly",
    "relatively",
    "essentially",
    "basically",
    "actually",
    "quite possibly",
]

CONTRACTION_RE = re.compile(r"\b\w+'(?:s|t|re|ve|ll|d|m)\b|\b\w+\u2019(?:s|t|re|ve|ll|d|m)\b", re.I)

# Irregular past participles that do not end in -ed/-en, so the suffix rule
# alone misses "is read", "is put", "was held".
IRREGULAR_PARTICIPLES = (
    "read|made|done|run|set|put|kept|held|found|left|lost|met|paid|said|"
    "told|cut|hit|let|split|spread|hurt|cost|heard|felt|sold|dealt|meant"
)
PASSIVE_RE = re.compile(
    r"\b(?:am|is|are|was|were|be|been|being|get|gets|got)\s+"
    r"(?:\w+ly\s+)?(?:\w+(?:ed|en|own|ought|uilt|ent)|" + IRREGULAR_PARTICIPLES + r")\b",
    re.I,
)

NOMINAL_RE = re.compile(r"\b\w{4,}(?:tion|sion|ment|ance|ence|ility|ization|isation)s?\b", re.I)
# Domain nouns that match NOMINAL_RE but name technical concepts, not slop
# (mirrors ru TECHNICAL_STEMS #33 and es #253). Full words; plurals fold in
# _tech().
TECHNICAL_NOUNS = frozenset(
    {
        "application",
        "authentication",
        "authorization",
        "compilation",
        "compression",
        "configuration",
        "connection",
        "deletion",
        "deployment",
        "description",
        "documentation",
        "deserialization",
        "encryption",
        "eviction",
        "execution",
        "implementation",
        "initialization",
        "installation",
        "integration",
        "maintainability",
        "migration",
        "optimization",
        "production",
        "reconciliation",
        "reference",
        "registration",
        "replication",
        "serialization",
        "subscription",
        "synchronization",
        "transaction",
        "transmission",
        "validation",
    }
)


# >>> excess-vocab (generated by scripts/import_kobak_lexicon.py - do not edit)
EXCESS_VOCAB_SOURCE = "Kobak et al. 2025, Science Advances 11(27):eadt3813, MIT license; berenslab/llm-excess-vocab commit 53db991 (2026-05-22), results/excess_words.csv, rows with type=style; tier 1 = intersection with the 21 focal words of 'Why does ChatGPT delve so much?' (arXiv:2406.07016)."
EXCESS_TIER1 = [
    "commendable",
    "compelling",
    "crucial",
    "delve",
    "delved",
    "delves",
    "delving",
    "elevate",
    "elevated",
    "elevates",
    "elevating",
    "fostering",
    "fosters",
    "intricate",
    "meticulous",
    "pivotal",
    "realm",
    "realms",
    "showcased",
    "showcases",
    "showcasing",
    "surpass",
    "surpassed",
    "surpasses",
    "surpassing",
    "underscore",
    "underscored",
    "underscores",
    "underscoring",
]
EXCESS_TIER2 = [
    "accentuates",
    "achieving",
    "acknowledges",
    "acknowledging",
    "across",
    "additionally",
    "address",
    "addresses",
    "addressing",
    "adept",
    "adhered",
    "adhering",
    "advancement",
    "advancements",
    "advancing",
    "advocates",
    "advocating",
    "affirming",
    "afflicted",
    "aiding",
    "aims",
    "akin",
    "align",
    "aligning",
    "aligns",
    "alongside",
    "amid",
    "amidst",
    "analysis",
    "announced",
    "apologizes",
    "approach",
    "assess",
    "assessed",
    "assessing",
    "assessments",
    "attains",
    "attributed",
    "augmenting",
    "avenue",
    "avenues",
    "based",
    "between",
    "bolster",
    "bolstered",
    "bolstering",
    "both",
    "broader",
    "burgeoning",
    "capabilities",
    "capitalizing",
    "categorized",
    "categorizes",
    "categorizing",
    "challenge",
    "challenges",
    "combating",
    "complex",
    "complicates",
    "complicating",
    "comprehend",
    "comprehending",
    "comprehensive",
    "comprising",
    "conditions",
    "conducted",
    "consequently",
    "consolidates",
    "contributing",
    "conversely",
    "correlating",
    "crafted",
    "crafting",
    "culminating",
    "customizing",
    "declare",
    "declared",
    "deductively",
    "delineates",
    "demonstrated",
    "demonstrates",
    "demonstrating",
    "dependability",
    "dependable",
    "despite",
    "detailing",
    "detrimentally",
    "diminishes",
    "diminishing",
    "discern",
    "discerned",
    "discernible",
    "discerning",
    "displaying",
    "disrupts",
    "distinct",
    "distinctions",
    "distinctive",
    "diverse",
    "during",
    "easing",
    "effectively",
    "elucidate",
    "elucidates",
    "elucidating",
    "embracing",
    "emerged",
    "emerges",
    "emphasises",
    "emphasising",
    "emphasize",
    "emphasizes",
    "emphasizing",
    "employed",
    "employing",
    "employs",
    "empowers",
    "emulating",
    "emulation",
    "enabling",
    "encapsulates",
    "encompass",
    "encompassed",
    "encompasses",
    "encompassing",
    "endangering",
    "endeavors",
    "endeavours",
    "enduring",
    "enhance",
    "enhanced",
    "enhancements",
    "enhances",
    "enhancing",
    "ensuring",
    "equipping",
    "escalating",
    "essentials",
    "evaluates",
    "evolving",
    "exacerbating",
    "examines",
    "exceeding",
    "excels",
    "exceptional",
    "exceptionally",
    "exerting",
    "exhibit",
    "exhibited",
    "exhibiting",
    "exhibits",
    "expedite",
    "expediting",
    "exploration",
    "explores",
    "facilitated",
    "facilitates",
    "facilitating",
    "featuring",
    "fight",
    "findings",
    "focusing",
    "formidable",
    "foundational",
    "furnish",
    "garnered",
    "garnering",
    "gauged",
    "grappling",
    "groundbreaking",
    "groundwork",
    "hardest",
    "harness",
    "harnesses",
    "harnessing",
    "heighten",
    "heightened",
    "highlight",
    "highlighting",
    "highlights",
    "hinder",
    "hinges",
    "hinting",
    "hold",
    "holds",
    "however",
    "identified",
    "illuminates",
    "illuminating",
    "imbalances",
    "impact",
    "impactful",
    "impacting",
    "impede",
    "impeding",
    "imperative",
    "impressive",
    "inadequately",
    "including",
    "incorporates",
    "incorporating",
    "indicating",
    "individuals",
    "influencing",
    "inherent",
    "initially",
    "innovative",
    "inquiries",
    "insights",
    "integrates",
    "integrating",
    "integration",
    "interconnectedness",
    "interplay",
    "into",
    "intricacies",
    "intricately",
    "introduces",
    "invaluable",
    "investigates",
    "involves",
    "involving",
    "juxtaposed",
    "leading",
    "leverages",
    "leveraging",
    "like",
    "limitations",
    "linked",
    "maintaining",
    "merges",
    "methodologies",
    "meticulously",
    "midst",
    "multifaceted",
    "necessitate",
    "necessitates",
    "necessitating",
    "necessity",
    "need",
    "notable",
    "notably",
    "noteworthy",
    "nuanced",
    "nuances",
    "observed",
    "offer",
    "offering",
    "offers",
    "optimizing",
    "orchestrating",
    "outcomes",
    "outlines",
    "overlook",
    "overlooking",
    "overwhelmed",
    "particularly",
    "paving",
    "persist",
    "pinpoint",
    "pinpointed",
    "pinpointing",
    "pioneering",
    "pioneers",
    "poised",
    "pose",
    "posed",
    "poses",
    "posing",
    "postponed",
    "potential",
    "potentially",
    "precise",
    "predominantly",
    "presents",
    "preserving",
    "pressing",
    "prevalent",
    "primarily",
    "primary",
    "promise",
    "promising",
    "pronounced",
    "propelling",
    "providing",
    "realizes",
    "recognizing",
    "refine",
    "refines",
    "refining",
    "reframing",
    "remains",
    "remarkable",
    "renowned",
    "research",
    "resulting",
    "rethink",
    "revealed",
    "revealing",
    "reveals",
    "revolutionize",
    "revolutionizing",
    "revolves",
    "role",
    "scrutinize",
    "scrutinized",
    "scrutinizing",
    "seamless",
    "seamlessly",
    "seeks",
    "serves",
    "serving",
    "shaping",
    "shedding",
    "signifying",
    "solidify",
    "spanned",
    "spanning",
    "specifically",
    "spurred",
    "stands",
    "statement",
    "stemming",
    "strategically",
    "strategies",
    "streamline",
    "streamlined",
    "streamlines",
    "streamlining",
    "struggle",
    "subsequently",
    "substantial",
    "substantiated",
    "substantiates",
    "surged",
    "surmount",
    "swift",
    "swiftly",
    "techniques",
    "their",
    "thereby",
    "these",
    "this",
    "thorough",
    "through",
    "transformative",
    "typically",
    "ultimately",
    "uncharted",
    "uncovering",
    "underexplored",
    "understanding",
    "unexplored",
    "unlocking",
    "unparalleled",
    "unraveling",
    "unveil",
    "unveiled",
    "unveiling",
    "unveils",
    "uphold",
    "upholding",
    "urging",
    "using",
    "utilized",
    "utilizes",
    "utilizing",
    "valuable",
    "various",
    "varying",
    "verifies",
    "versatility",
    "wandering",
    "warranting",
    "were",
    "while",
    "within",
    "yielding",
]
EXCESS_TIER1_RE = re.compile(
    r"\b(" + "|".join(re.escape(w) for w in EXCESS_TIER1) + r")\b", re.IGNORECASE
)
EXCESS_TIER2_RE = re.compile(
    r"\b(" + "|".join(re.escape(w) for w in EXCESS_TIER2) + r")\b", re.IGNORECASE
)
# <<< excess-vocab

# One source of truth for the Kobak pin: RULEPACK references the
# generated EXCESS_VOCAB_SOURCE instead of restating the commit sha.
RULEPACK["sources"] = {"kobak-excess-vocab": EXCESS_VOCAB_SOURCE}


def _tech(word):
    """True if the word is a technical-register noun (plural folded)."""
    w = word.lower()
    return w in TECHNICAL_NOUNS or w.endswith("s") and w[:-1] in TECHNICAL_NOUNS


ING_MAIN_RE = re.compile(r"(?:^|(?<=[.!?]\s))\s*\w+ing\b", re.I)
# Sentence-initial words that merely end in "-ing" and are not participle
# openers (issue #13). Imperatives like "Bring the file." are good STE.
ING_STOP = frozenset(
    {
        "anything",
        "bring",
        "cling",
        "during",
        "everything",
        "evening",
        "fling",
        "king",
        "morning",
        "nothing",
        "offspring",
        "ring",
        "something",
        "spring",
        "sting",
        "string",
        "swing",
        "thing",
        "wing",
    }
)
MODAL_RE = re.compile(r"\b(?:could|should|would|may|might)\b", re.I)
WORD_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9'\u2019\-/]*")

# --- markup that must not be scored -------------------------------------------

FRONTMATTER_RE = re.compile(r"\A---\r?\n.*?\r?\n---\r?\n", re.S)
IGNORE_RE = re.compile(r"<!--\s*anti-slop:\s*off\s*-->.*?<!--\s*anti-slop:\s*on\s*-->", re.S | re.I)
# Inline overrule for the line it sits on: <!-- anti-slop: ignore banned_word, all -->
SUPPRESS_RE = re.compile(r"<!--\s*anti-slop:\s*ignore\s+(.*?)\s*-->", re.I | re.S)
FENCE_RE = re.compile(r"```.*?```", re.S)
INLINE_CODE_RE = re.compile(r"`[^`]*`")
MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
MD_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
BARE_URL_RE = re.compile(r"https?://\S+")
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)


def preprocess(text):
    """Remove everything that is markup, not prose.

    Frontmatter, ignored regions, code, image and link targets, bare URLs,
    and HTML comments are not written in prose mode, so scoring them adds
    noise to the result.
    """
    t = FRONTMATTER_RE.sub("", text)
    t = IGNORE_RE.sub(" ", t)
    t = FENCE_RE.sub(" ", t)
    t = INLINE_CODE_RE.sub(" ", t)
    t = MD_IMAGE_RE.sub(" ", t)
    t = MD_LINK_RE.sub(r"\1", t)
    t = BARE_URL_RE.sub(" ", t)
    t = HTML_COMMENT_RE.sub(" ", t)
    return t


def sentences(text):
    out = []
    for line in text.split("\n"):
        s = line.strip()
        if not s:
            continue
        s = re.sub(r"^\s*#{1,6}\s*", "", s)
        s = re.sub(r"^\s*(?:[-*+\u2022]|\d+[.)])\s+", "", s)
        if not s:
            continue
        for p in re.split(r"(?<=[.!?])\s+", s):
            p = p.strip()
            if p:
                out.append(p)
    return out


def wc(s):
    return len(WORD_RE.findall(s))


def phrase_search_text(text):
    """Lowercase phrase input and fold the one typographic apostrophe used by
    English contractions. The one-code-point replacement preserves spans in
    the original text for diagnostics without broad Unicode normalization.
    """
    return text.lower().replace("\u2019", "'")


def phrase_matches(text, phrases):
    """Return [(phrase, span)], charging each span once (issue #18).

    Longest phrase wins, so 'delve into' is one hit, not 'delve' plus
    'delve into'. The lists are deliberately kept per-language, so this
    mirrors the Russian helper instead of sharing it.
    """
    low = phrase_search_text(text)
    found, taken = [], []
    for ph in sorted(phrases, key=len, reverse=True):
        pat = r"(?<![a-z])" + re.escape(ph.lower()) + r"(?![a-z])"
        for m in re.finditer(pat, low):
            start, end = m.span()
            if any(start >= s and end <= e for s, e in taken):
                continue
            taken.append((start, end))
            found.append((ph, (start, end)))
    found.sort(key=lambda f: f[1][0])
    return found


def count_phrases(text, phrases):
    hits = [ph for ph, _ in phrase_matches(text, phrases)]
    return len(hits), hits


PHRASE_GROUPS = (
    ("banned_word", BANNED),
    ("marketing_adjective", MARKETING),
    ("ai_slop", AI_SLOP),
    ("modal_hedge", HEDGE),
)

# The slop bucket of the score split (issue #2). Every other category is
# controlled-language: correct for manuals, advisory for prose.
SLOP_CATEGORIES = tuple(cat for cat, _ in PHRASE_GROUPS)

# Rule ids in _OFF are dropped from counts, findings and the gate.
# Populated by --off on the CLI and by the wrapper config in-process.
_OFF: set = set()


def categorised_matches(text, groups=PHRASE_GROUPS):
    """Return [(category, phrase, span)], one charge per span (issue #21).

    phrase_matches() guards one list at a time, so 'delve' in BANNED and
    'delve into' in AI_SLOP would each fire on the same words. Scanning the
    lists together, longest phrase first, keeps the count honest whichever
    list an entry sits in. A tie goes to the earlier group; LexiconIntegrity
    keeps one phrase out of two lists so ties stay hypothetical.
    """
    low = phrase_search_text(text)
    pairs = [(cat, ph) for cat, phrases in groups for ph in phrases]
    pairs.sort(key=lambda cp: len(cp[1]), reverse=True)
    found, taken = [], []
    for cat, ph in pairs:
        pat = r"(?<![a-z])" + re.escape(ph.lower()) + r"(?![a-z])"
        for m in re.finditer(pat, low):
            start, end = m.span()
            if any(start >= s and end <= e for s, e in taken):
                continue
            taken.append((start, end))
            found.append((cat, ph, (start, end)))
    found.sort(key=lambda f: f[2][0])
    return found


def _ing_main_count(text):
    """Sentence-initial -ing matches, minus the non-participle stoplist."""
    return sum(1 for m in ING_MAIN_RE.finditer(text) if m.group(0).strip().lower() not in ING_STOP)


MIN_RATE_WORDS = 25


def excess_vocabulary(text):
    """Kobak et al. excess-vocabulary counts; advisory, never in the total.

    Reported only with --excess. Tier 1 words are cross-validated markers
    (the excess-vocabulary study intersected with the focal-word list);
    tier 2 is the rest of the style vocabulary. Both are informational:
    they do not raise the score and do not change the exit code.
    """
    words = len(re.findall(r"\w+", text))
    rate = max(words, MIN_RATE_WORDS)
    t1 = [m.group(0).lower() for m in EXCESS_TIER1_RE.finditer(text)]
    t2 = [m.group(0).lower() for m in EXCESS_TIER2_RE.finditer(text)]
    return {
        "tier1": len(t1),
        "tier2": len(t2),
        "tier1_per100w": round(len(t1) * 100.0 / rate, 2),
        "tier2_per100w": round(len(t2) * 100.0 / rate, 2),
        "sample_tier1": list(dict.fromkeys(t1))[:8],
        "sample_tier2": list(dict.fromkeys(t2))[:8],
    }


def lint(text, excess=False):
    text = preprocess(text)
    sents = sentences(text)
    words = sum(wc(s) for s in sents) or 1
    # Rates need a denominator floor: one violation in a 4-word snippet
    # would otherwise score 25/100w. Counts stay raw.
    rate = max(words, MIN_RATE_WORDS)

    v = {}
    v["long_sentence(>20w)"] = sum(1 for s in sents if wc(s) > 20)
    v["semicolon"] = text.count(";")
    v["contraction"] = len(CONTRACTION_RE.findall(text))
    v["passive_voice"] = len(PASSIVE_RE.findall(text))
    v["ing_main_verb"] = _ing_main_count(text)
    v["nominalization"] = sum(1 for w in NOMINAL_RE.findall(text) if not _tech(w))
    cm = categorised_matches(text)
    bh = [ph for cat, ph, _ in cm if cat == "banned_word"]
    mh = [ph for cat, ph, _ in cm if cat == "marketing_adjective"]
    ah = [ph for cat, ph, _ in cm if cat == "ai_slop"]
    v["banned_word"] = len(bh)
    v["marketing_adjective"] = len(mh)
    v["ai_slop"] = len(ah)
    v["modal_hedge"] = len(MODAL_RE.findall(text)) + sum(
        1 for cat, _, _ in cm if cat == "modal_hedge"
    )

    paras = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    v["long_paragraph(>6s)"] = sum(1 for p in paras if len(sentences(p)) > 6)

    for rule in _OFF:
        v.pop(rule, None)

    total = sum(v.values())
    slop = sum(v.get(cat, 0) for cat in SLOP_CATEGORIES)
    result = {
        "words": words,
        "sentences": len(sents),
        "violations": v,
        "per100w": {k: round(x * 100.0 / rate, 2) for k, x in v.items()},
        "total": total,
        "total_per100w": round(total * 100.0 / rate, 2),
        "slop": slop,
        "cl": total - slop,
        "slop_per100w": round(slop * 100.0 / rate, 2),
        "cl_per100w": round((total - slop) * 100.0 / rate, 2),
        "em_dash(slop-marker)": text.count("\u2014"),
        "longest_sentence_words": max((wc(s) for s in sents), default=0),
        "sample_banned": list(dict.fromkeys(bh))[:8],
        "sample_marketing": list(dict.fromkeys(mh))[:8],
        "sample_ai_slop": list(dict.fromkeys(ah))[:8],
    }
    if excess:
        result["excess_vocab"] = excess_vocabulary(text)
    return result


SUGGEST = {
    "long_sentence(>20w)": "Split into sentences of 20 words or fewer.",
    "semicolon": "Use a full stop. One sentence, one idea.",
    "contraction": "Write both words in full.",
    "passive_voice": "Name the actor. Use active voice.",
    "ing_main_verb": "Start with the subject and a finite verb.",
    "nominalization": "Prefer the verb form.",
    "banned_word": "Use the plain word.",
    "marketing_adjective": "Delete, or give the number that proves it.",
    "ai_slop": "Delete the filler phrase.",
    "modal_hedge": "State the fact or the condition.",
    "long_paragraph(>6s)": "Split into paragraphs of 6 sentences or fewer.",
}

# Severity answers the question a rate cannot: is this finding disqualifying
# on its own? Only two categories reach "major", and both are information
# loss rather than taste - filler that carries no bits and marks the text as
# machine-written, and an adjective asserting a quality nobody measured.
# Everything else is register or rhythm, which --max already weighs by volume.
SEVERITY = {
    "long_sentence(>20w)": "minor",
    "semicolon": "minor",
    "contraction": "minor",
    "passive_voice": "minor",
    "ing_main_verb": "note",
    "nominalization": "minor",
    "banned_word": "minor",
    "marketing_adjective": "major",
    "ai_slop": "major",
    "modal_hedge": "minor",
    "long_paragraph(>6s)": "note",
}
# Ascending. --max-severity names the highest tier a run tolerates, so
# "--max-severity minor" fails on a major finding and nothing below it.
SEVERITY_ORDER = ("note", "minor", "major")


def severity_of(category):
    """The tier for a diagnostics category."""
    return SEVERITY.get(category, "minor")

REPLACE = {
    "utilize": "use",
    "utilise": "use",
    "utilization": "use",
    "leverage": "use",
    "leveraging": "use",
    "facilitate": "help",
    "facilitates": "helps",
    "commence": "start",
    "terminate": "end",
    "endeavor": "try",
    "endeavour": "try",
    "ascertain": "find out",
    "aforementioned": "above",
    "heretofore": "until now",
    "thereof": "of it",
    "herein": "here",
    "whilst": "while",
    "amongst": "among",
    "in order to": "to",
    "due to the fact that": "because",
    "for the purpose of": "to",
    "in the event that": "if",
    "at this point in time": "now",
    "prior to": "before",
    "subsequent to": "after",
    "with regard to": "about",
    "in terms of": "in",
    "a number of": "several",
    "the vast majority of": "most",
    "utilizes": "uses",
    "utilized": "used",
    "utilising": "using",
    "utilised": "used",
    "leverages": "uses",
    "leveraged": "used",
    "delve": "examine",
    "delves": "examines",
    "delved": "examined",
    "delving": "examining",
    "harness": "use",
    "harnesses": "uses",
    "harnessing": "using",
    "showcase": "show",
    "showcases": "shows",
    "showcasing": "showing",
    "unlock": "enable",
    "unlocks": "enables",
    "unlocking": "enabling",
    "elevate": "improve",
    "elevates": "improves",
    "elevating": "improving",
    "empower": "let",
    "empowers": "lets",
    "empowering": "letting",
    "embark": "start",
    "embarks": "starts",
    "embarking": "starting",
    "comprehensive": "full",
    "plethora": "many",
    "myriad": "many",
    "boasts": "has",
}


def _phrase_hits(text, phrases, lineno, category, out):
    for ph, _span in phrase_matches(text, phrases):
        rep = REPLACE.get(ph.lower())
        sug = f"Use '{rep}' instead." if rep else SUGGEST[category]
        out.append((lineno, category, ph, sug))


def _categorised_hits(text, lineno, out):
    """Per-line phrase findings, one charge per span across all lists."""
    for cat, ph, _span in categorised_matches(text):
        rep = REPLACE.get(ph.lower())
        sug = f"Use '{rep}' instead." if rep else SUGGEST[cat]
        out.append((lineno, cat, ph, sug))


def suppressed_rules(s):
    """The rule names an inline `anti-slop: ignore` comment overrules, or None.

    None keeps "no comment here" apart from "a comment naming nothing". Names
    are lowercased and `all` covers every rule on the line. An unknown name
    matches no rule and is not an error: the finding it meant to hide is still
    reported, which is how the typo surfaces.
    """
    m = SUPPRESS_RE.search(s)
    if m is None:
        return None
    return {part.strip().lower() for part in re.split(r"[,\s]+", m.group(1)) if part.strip()}


def is_suppressed(row, suppressed_on):
    """True when the line this finding sits on overruled its rule."""
    names = suppressed_on.get(row[0])
    if not names:
        return False
    return "all" in names or row[1].lower() in names


def diagnostics(text):
    """Per-line findings: list of (line, category, match, suggestion).

    Reads the original text, so line numbers match the editor. Skips
    frontmatter, fences, ignored regions, comments; strips inline markup.
    A line can overrule rules for itself with an inline
    `<!-- anti-slop: ignore RULE[, ...] -->`; the comment is removed before
    the scan, so it cannot create findings of its own.
    """
    out = []
    suppressed_on = {}
    lines = text.split("\n")
    in_fm = bool(FRONTMATTER_RE.match(text))
    fm_end = 0
    if in_fm:
        m = re.search(r"\r?\n---\r?\n", text[4:])
        if m:
            fm_end = text[:].count("\n", 0, 4 + m.end())
    in_fence = in_ignore = False
    para_start, para_sents = None, 0
    for i, line in enumerate(lines, 1):
        if i <= fm_end:
            continue
        s = line.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if re.search(r"<!--\s*anti-slop:\s*off\s*-->", s, re.I):
            in_ignore = True
            continue
        if re.search(r"<!--\s*anti-slop:\s*on\s*-->", s, re.I):
            in_ignore = False
            continue
        names = suppressed_rules(s)
        if names is not None:
            suppressed_on[i] = names
        if in_ignore or re.fullmatch(r"<!--.*-->", s):
            continue
        if names is not None:
            s = SUPPRESS_RE.sub(" ", s).strip()
            if not s:
                continue
        s = INLINE_CODE_RE.sub(" ", s)
        s = MD_IMAGE_RE.sub(" ", s)
        s = MD_LINK_RE.sub(r"\1", s)
        s = BARE_URL_RE.sub(" ", s)
        s = re.sub(r"^\s*#{1,6}\s*", "", s)
        s = re.sub(r"^\s*(?:[-*+\u2022]|\d+[.)])\s+", "", s)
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
        parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", s) if p.strip()]
        para_sents += len(parts)
        for p in parts:
            if wc(p) > 20:
                out.append(
                    (
                        i,
                        "long_sentence(>20w)",
                        f"{wc(p)} words: " + (p[:47] + "..." if len(p) > 50 else p),
                        SUGGEST["long_sentence(>20w)"],
                    )
                )
        for _ in re.finditer(";", s):
            out.append((i, "semicolon", ";", SUGGEST["semicolon"]))
        for cre, cat in (
            (CONTRACTION_RE, "contraction"),
            (PASSIVE_RE, "passive_voice"),
            (ING_MAIN_RE, "ing_main_verb"),
            (NOMINAL_RE, "nominalization"),
            (MODAL_RE, "modal_hedge"),
        ):
            for m in cre.finditer(s):
                if cre is ING_MAIN_RE and m.group(0).strip().lower() in ING_STOP:
                    continue
                if cre is NOMINAL_RE and _tech(m.group(0)):
                    continue
                out.append((i, cat, m.group(0), SUGGEST[cat]))
        _categorised_hits(s, i, out)
    if para_start is not None and para_sents > 6:
        out.append(
            (
                para_start,
                "long_paragraph(>6s)",
                f"{para_sents} sentences",
                SUGGEST["long_paragraph(>6s)"],
            )
        )
    if suppressed_on:
        out = [row for row in out if not is_suppressed(row, suppressed_on)]
    out.sort(key=lambda d: (d[0], d[1]))
    return out


def _gh_escape(v):
    return v.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def select(rows, only):
    """Keep the diagnostics that belong to the component being gated.

    --only moved the threshold and nothing else. `--only slop` still printed
    every controlled-language finding and still reported the combined score,
    so the output argued for edits the gate was not asking for.
    """
    rows = [row for row in rows if row[1] not in _OFF]
    if only not in ("slop", "cl"):
        return rows
    want_slop = only == "slop"
    return [row for row in rows if (row[1] in SLOP_CATEGORIES) == want_slop]


LEVELS = {
    # error: a reader would act on the text wrongly (the STE list forbids the
    # word; a marketing adjective claims what the text cannot support).
    # warning: readable but heavy. Nothing here earns `note`: --excess output
    # is advisory, never scored, and never reaches SARIF.
    "banned_word": "error",
    "marketing_adjective": "error",
    "long_sentence": "warning",
    "long_paragraph": "warning",
    "passive_voice": "warning",
    "nominalization": "warning",
    "modal_hedge": "warning",
    "ai_slop": "warning",
}


def rule_level(rule_id):
    """SARIF level for a rule. Unknown rules gate as warnings, not errors."""
    return LEVELS.get(rule_id, "warning")


def format_sarif(name, r, text, only):
    """Format results as SARIF 2.1.0 for enterprise tool integration."""
    # Define rules based on violation categories
    rules = [
        {
            "id": "nominalization",
            "name": "Nominalization",
            "shortDescription": {
                "text": "Unnecessary nominalization (e.g., 'utilization' instead of 'use')"
            },
            "helpUri": "https://gitlab.com/ameobius-ai/anti-slop-kit/-/blob/main/en/SKILL.md",
        },
        {
            "id": "passive_voice",
            "name": "Passive Voice",
            "shortDescription": {
                "text": "Passive voice construction (e.g., 'is handled' instead of 'handles')"
            },
            "helpUri": "https://gitlab.com/ameobius-ai/anti-slop-kit/-/blob/main/en/SKILL.md",
        },
        {
            "id": "long_sentence",
            "name": "Long Sentence",
            "shortDescription": {"text": "Sentence exceeds 20 words"},
            "helpUri": "https://gitlab.com/ameobius-ai/anti-slop-kit/-/blob/main/en/SKILL.md",
        },
        {
            "id": "banned_word",
            "name": "Banned Word",
            "shortDescription": {"text": "Banned word from ASD-STE100 list"},
            "helpUri": "https://gitlab.com/ameobius-ai/anti-slop-kit/-/blob/main/en/SKILL.md",
        },
        {
            "id": "marketing_adjective",
            "name": "Marketing Adjective",
            "shortDescription": {"text": "Marketing language that adds no technical value"},
            "helpUri": "https://gitlab.com/ameobius-ai/anti-slop-kit/-/blob/main/en/SKILL.md",
        },
        {
            "id": "ai_slop",
            "name": "AI Slop",
            "shortDescription": {"text": "Common AI-generated filler phrases"},
            "helpUri": "https://gitlab.com/ameobius-ai/anti-slop-kit/-/blob/main/en/SKILL.md",
        },
        {
            "id": "modal_hedge",
            "name": "Modal Hedge",
            "shortDescription": {"text": "Hedging language that weakens statements"},
            "helpUri": "https://gitlab.com/ameobius-ai/anti-slop-kit/-/blob/main/en/SKILL.md",
        },
    ]

    for rule in rules:
        rule["defaultConfiguration"] = {"level": rule_level(rule["id"])}

    # Build results from findings
    results = []
    if text is not None:
        for line_num, cat, match, sug in select(diagnostics(text), only):
            # Map category to rule index
            rule_id = (
                cat.replace("(>20w)", "")
                .replace("(>6s)", "")
                .replace("_verb", "")
                .replace("_voice", "")
            )
            rule_index = next((i for i, r in enumerate(rules) if rule_id in r["id"]), 0)

            results.append(
                {
                    "ruleId": rules[rule_index]["id"],
                    "ruleIndex": rule_index,
                    "level": rule_level(rules[rule_index]["id"]),
                    "message": {"text": f"{match} → {sug}"},
                    "locations": [
                        {
                            "physicalLocation": {
                                "artifactLocation": {"uri": name},
                                "region": {"startLine": line_num},
                            }
                        }
                    ],
                }
            )

    sarif = {
        "version": "2.1.0",
        "$schema": "https://raw.githubusercontent.com/oasis-tcs/sarif-spec/master/Schemata/sarif-schema-2.1.0.json",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "anti-slop-kit",
                        "version": "1.0.0",
                        "informationUri": "https://gitlab.com/ameobius-ai/anti-slop-kit",
                        "rules": rules,
                    }
                },
                "results": results,
            }
        ],
    }

    return sarif


def report(
    name,
    r,
    as_json,
    max_score,
    explain=False,
    fmt="text",
    text=None,
    breakdown=False,
    only=None,
    max_severity=None,
    severity_text=None,
):
    count, metric, label = r["total"], r["total_per100w"], "per 100 words"
    if only == "slop":
        count, metric, label = r["slop"], r["slop_per100w"], "slop per 100 words"
    elif only == "cl":
        count, metric, label = r["cl"], r["cl_per100w"], "cl per 100 words"
    if as_json:
        output = {name: r}
        if text is not None:
            findings = []
            for line_num, cat, match, sug in select(diagnostics(text), only):
                findings.append(
                    {
                        "line": line_num,
                        "rule": cat,
                        "match": match,
                        "suggestion": sug,
                        "severity": severity_of(cat),
                    }
                )
            output[name]["findings"] = findings
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        line = (
            f"{os.path.basename(name):28} words={r['words']:5d} "
            f"total={count:4d} per100w={metric:6.2f} "
            f"maxsent={r['longest_sentence_words']:3d}"
        )
        if breakdown:
            line += f" slop={r['slop']:4d} cl={r['cl']:4d}"
        if only:
            line += f" only={only}"
        if "excess_vocab" in r:
            ev = r["excess_vocab"]
            line += f" excess_t1={ev['tier1']:3d} excess_t2={ev['tier2']:3d}"
        print(line)
    if text is not None and fmt == "sarif":
        sarif = format_sarif(name, r, text, only)
        print(json.dumps(sarif, ensure_ascii=False, indent=2))
    elif text is not None and fmt == "github" and not as_json:
        for line, cat, match, sug in select(diagnostics(text), only):
            print(
                f"::warning file={name},line={line},title={cat}::"
                f"{_gh_escape(match)} -- {_gh_escape(sug)}"
            )
    elif text is not None and explain and not as_json:
        for line, cat, match, sug in select(diagnostics(text), only):
            print(f"  L{line:<5} {cat:22} {match!r:40} {sug}")
    failed = False
    if max_score is not None and metric > max_score:
        print(
            f"FAIL {name}: {metric:.2f} {label} " f"is above the limit of {max_score:.2f}",
            file=sys.stderr,
        )
        failed = True
    # The severity veto reads the findings, so it works on a stdin run too:
    # text is None there only to keep findings out of the JSON, not because
    # the text is missing.
    gate_text = text if text is not None else severity_text
    if max_severity is not None and gate_text is not None:
        limit = SEVERITY_ORDER.index(max_severity)
        over = [
            row
            for row in select(diagnostics(gate_text), only)
            if SEVERITY_ORDER.index(severity_of(row[1])) > limit
        ]
        if over:
            print(
                f"FAIL {name}: {len(over)} finding(s) above the tolerated severity "
                f"'{max_severity}' (--max-severity)",
                file=sys.stderr,
            )
            for row in over[:10]:
                print(
                    f"  L{row[0]:<5} {row[1]:22} {severity_of(row[1]):6} {row[2]!r}",
                    file=sys.stderr,
                )
            if len(over) > 10:
                print(f"  ... and {len(over) - 10} more", file=sys.stderr)
            failed = True
    return 1 if failed else 0


def run(
    files,
    as_json=False,
    max_score=None,
    explain=False,
    fmt="text",
    breakdown=False,
    only=None,
    excess=False,
    max_severity=None,
):
    if not files:
        stdin_text = sys.stdin.read()
        return report(
            "<stdin>",
            lint(stdin_text, excess=excess),
            True,
            max_score,
            only=only,
            max_severity=max_severity,
            severity_text=stdin_text,
        )
    expanded = []
    for f in files:
        expanded += sorted(glob.glob(f)) if any(c in f for c in "*?[") else [f]
    failed = 0
    for f in expanded:
        try:
            with open(f, encoding="utf-8") as fh:
                text = fh.read()
        except OSError as exc:
            print(f"ERROR {f}: {exc}", file=sys.stderr)
            return 2
        failed += report(
            f,
            lint(text, excess=excess),
            as_json,
            max_score,
            explain,
            fmt,
            text,
            breakdown,
            only,
            max_severity,
        )
    return 1 if failed else 0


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

    as_json, max_score, explain, fmt, files = False, None, False, "text", []
    breakdown, only, excess = False, None, False
    _OFF.clear()
    max_severity = None
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--excess":
            excess = True
        elif a == "--json":
            as_json = True
        elif a == "--explain":
            explain = True
        elif a == "--format":
            i += 1
            if i >= len(argv) or argv[i] not in ("text", "github", "sarif"):
                print("ERROR: --format needs text, github, or sarif", file=sys.stderr)
                return 2
            fmt = argv[i]
        elif a.startswith("--format="):
            fmt = a.split("=", 1)[1]
            if fmt not in ("text", "github", "sarif"):
                print(f"ERROR: unknown format {fmt}", file=sys.stderr)
                return 2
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
        elif a == "--max-severity":
            i += 1
            if i >= len(argv) or argv[i] not in SEVERITY_ORDER:
                print(
                    f"ERROR: --max-severity needs one of {', '.join(SEVERITY_ORDER)}",
                    file=sys.stderr,
                )
                return 2
            max_severity = argv[i]
        elif a.startswith("--max-severity="):
            max_severity = a.split("=", 1)[1]
            if max_severity not in SEVERITY_ORDER:
                print(
                    f"ERROR: --max-severity needs one of {', '.join(SEVERITY_ORDER)}",
                    file=sys.stderr,
                )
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
    return run(files, as_json, max_score, explain, fmt, breakdown, only, excess, max_severity)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))


# === MARKDOWN STRUCTURE ANALYSIS ===

# === MARKDOWN STRUCTURE AND CODE COMMENT CHECKS (shared engine) ===
# The engine lives in tools/aslint/doc_checks.py (W5.3); this file keeps
# the English messages and patterns as data. The zero-argument
# constructors are part of the tested API, hence the thin subclasses.

MD_MSGS = {
    "heading_jump": "Heading level jumps from H{prev_level} to H{level}",
    "section_long": "Section has {length} lines (max 30)",
    "section_short": "Section has only {length} line(s)",
    "section_long_final": "Final section has {length} lines (max 30)",
    "code_no_lang": "Code block without language specification",
    "long_list": "Long list with {list_count} items (consider prose or table)",
    "long_list_end": "Long list with {list_count} items at end (consider prose or table)",
    "list_starts": "List starts here",
}

CC_MSGS = {
    "low_ratio": "Very low comment ratio ({ratio:.1%}) for {code_lines} code lines",
    "high_ratio": "Very high comment ratio ({ratio:.1%})",
    "ratio_text": "{comment_lines} comments, {code_lines} code",
    "todo": "TODO in comment (track in issue system instead)",
    "what_not_why": "Comment explains WHAT, not WHY",
}

OBVIOUS_PATTERNS = [
    (r"#\s*increment\s*(counter|variable|i|j|k)\s*$", "obvious: increment"),
    (r"#\s*return\s*(the\s*)?(value|result)\s*$", "obvious: return"),
    (r"#\s*check\s*if\s*$", "obvious: check if"),
    (r"//\s*increment\s*(counter|variable|i|j|k)\s*$", "obvious: increment"),
    (r"//\s*return\s*(the\s*)?(value|result)\s*$", "obvious: return"),
]

WHAT_PATTERNS = [
    r"#\s*(this\s+)?(function|method|loop)\s+(does|returns|checks)",
    r"#\s*(this\s+)?(variable|field)\s+(holds|stores|contains)",
    r"//\s*(this\s+)?(function|method|loop)\s+(does|returns|checks)",
    r"//\s*(this\s+)?(variable|field)\s+(holds|stores|contains)",
]


class MarkdownStructureAnalyzer(_MarkdownStructureAnalyzerBase):
    """English locale binding for the shared markdown analyzer."""

    def __init__(self):
        super().__init__(MD_MSGS)


class CodeCommentAnalyzer(_CodeCommentAnalyzerBase):
    """English locale binding for the shared code-comment analyzer."""

    def __init__(self):
        super().__init__(CC_MSGS, OBVIOUS_PATTERNS, WHAT_PATTERNS)


def check_markdown_structure(lines):
    """Run markdown structure analysis."""
    analyzer = MarkdownStructureAnalyzer()
    return analyzer.analyze(lines)


def check_code_comments(lines):
    """Run code comment analysis."""
    analyzer = CodeCommentAnalyzer()
    return analyzer.analyze(lines)
