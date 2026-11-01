#!/usr/bin/env python3
"""
ru-ste-lint - anti-slop linter for Russian technical prose.

Score = violations per 100 words (lower is cleaner).
Basis: GOST R 58049-2017 clause 8.2.3 (UTR) mechanics + Russian AI-slop markers.

Usage:
    python3 ru-ste-lint.py draft.md [more.md ...]
    python3 ru-ste-lint.py --max 5 docs/*.md   # exit 1 if a file scores above 5
    python3 ru-ste-lint.py --max-severity minor docs/*.md   # exit 1 on any finding above minor
    cat draft.md | python3 ru-ste-lint.py
    python3 ru-ste-lint.py --json draft.md
    python3 ru-ste-lint.py --version           # rulepack id, version, target
    python3 ru-ste-lint.py --explain draft.md   # per-line findings with fixes
    python3 ru-ste-lint.py --format github --max 5 docs/*.md   # CI annotations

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
    "id": "ru-ste",
    "version": "2026.09",
    "calibrated": "2026-09-21",
    "target": "LLM slop baseline: RLHF assistant prose, 2024-2026",
    # external rule sources, pinned; this pack has none yet
    "sources": {},
}

# --- lexicon -----------------------------------------------------------------

CLERICAL = [
    "в целях",
    "с целью",
    "в случае если",
    "в случае, если",
    "при наличии",
    "при отсутствии",
    "в связи с тем что",
    "в связи с тем, что",
    "в соответствии с",
    "в рамках",
    "в части",
    "в отношении",
    "по вопросу",
    "на предмет",
    "в целом ряде случаев",
    "в настоящее время",
    "на сегодняшний день",
    "в данный момент",
    "данный",
    "данного",
    "данной",
    "данные меры",
    "вышеуказанный",
    "вышеупомянутый",
    "нижеследующий",
    "осуществлять",
    "осуществляется",
    "осуществляют",
    "осуществление",
    "производить",
    "производится",
    "производятся",
    "реализовывать",
    "реализуется",
    "обеспечивать",
    "обеспечивается",
    "позволяет обеспечить",
    "имеет место",
    "является",
    "являются",
    "являлся",
    "представляет собой",
    "путем",
    "посредством",
    "ввиду того что",
    "с тем чтобы",
    "для того чтобы",
    "необходимо отметить",
    "следует отметить",
    "стоит отметить",
    "важно понимать",
    "важно отметить",
    "нужно понимать",
    "как известно",
    "не секрет что",
    "не секрет, что",
    "произвести",
    "осуществить",
    "нельзя не отметить",
    "в настоящий момент",
]

MARKETING = [
    "инновационный",
    "инновационное",
    "инновационная",
    "уникальный",
    "уникальное",
    "уникальная",
    "передовой",
    "передовые",
    "передовых",
    "лидирующий",
    "лидирующие",
    "ведущий поставщик",
    "мощный",
    "мощная",
    "мощные",
    "гибкий инструмент",
    "надежное решение",
    "качественный сервис",
    "комплексный подход",
    "индивидуальный подход",
    "команда профессионалов",
    "широкий спектр",
    "широкий ассортимент",
    "бесшовный",
    "бесшовная",
    "бесшовно",
    "бесшовное",
    "бесшовные",
    "бесшовного",
    "бесшовной",
    "бесшовную",
    "бесшовному",
    "бесшовном",
    "бесшовны",
    "бесшовных",
    "бесшовным",
    "бесшовными",
    "революционный",
    "прорывной",
    "первоклассный",
    "высокотехнологичный",
    "беспрецедентный",
    "максимально эффективно",
    "оптимальное решение",
    "лучшие практики",
    "в кратчайшие сроки",
    "мирового уровня",
]

AI_SLOP = [
    "давайте разберемся",
    "давайте рассмотрим",
    "погрузимся",
    "давайте погрузимся",
    "в современном мире",
    "в эпоху цифровизации",
    "в мире технологий",
    "отличный вопрос",
    "надеюсь, это помогло",
    "надеюсь это помогло",
    "надеюсь, я помог",
    "если коротко",
    "подводя итог",
    "в заключение хочется",
    "стоит подчеркнуть",
    "игра меняется",
    "меняет правила игры",
    "не просто инструмент",
    "это не просто",
    "четко, по делу, без воды",
    "без лишней воды",
    "простыми словами говоря",
]

HEDGE = [
    "возможно",
    "вероятно",
    "как правило",
    "в большинстве случаев",
    "может быть",
    "скорее всего",
    "в некотором смысле",
    "довольно часто",
    "относительно",
    "достаточно часто",
    "в принципе",
    "по сути",
    "фактически",
    "в общем-то",
    "так сказать",
    "на самом деле",
    "своего рода",
    "в плане",
]

# verbal-noun suffixes (nominalization)
NOMINAL_RE = re.compile(
    r"\b[а-яё]{3,}(?:ание|ения|ение|аний|ений|ация|ации|аций|ирование|"
    r"ирования|ированию|изация|изации)\b",
    re.I,
)

# participles: -ущий/-ющий/-ащий/-ящий/-вший/-нный/-емый/-имый
PARTICIPLE_RE = re.compile(
    r"\b[а-яё]{3,}(?:ующ|ирующ|ующи|ющий|ющая|ющее|ющие|ющих|ющим|ющего|"
    r"ащий|ящий|ящая|ящие|ящих|вший|вшая|вшие|вших|вшего|"
    r"нный|нная|нное|нные|нных|нным|нного|емый|емая|емые|емых|имый|имая|имые)\b",
    re.I,
)

# Лексикализованные прилагательные на -щий, а не причастия (issue #14):
# «следующий раздел» не образовано от глагола в контексте документации.
PARTICIPLE_STOP = (
    "следующ",
    "соответствующ",
    "настоящ",
    "подходящ",
    "существующ",
    "вышеупомянут",
    "нижеследующ",
)

# Технический регистр (issue #33): стандартная терминология
# хранилищ/систем. Отглагольные существительные, пассив и причастия,
# образованные от этих основ, — корректные слова в документации,
# не AI-слоп. Нормализация: нижний регистр, ё→е; сопоставление по
# префиксу (основа ловит все словоформы).
TECHNICAL_STEMS = (
    # storage / cache / eviction / deletion / usage
    "кэшировани",
    "кешировани",
    "кэширу",
    "кеширу",
    "вытеснени",
    "вытесня",
    "удалени",
    "удаля",
    "использовани",
    "использу",
    "хранени",
    "храня",
    # connect / process / compress / encrypt / auth / config
    "подключени",
    "подключа",
    "соединени",
    "соединя",
    "обработк",
    "обрабатыва",
    "сжати",
    "шифровани",
    "аутентификаци",
    "авторизаци",
    "конфигураци",
    "настраива",
    "интеграци",
    "маршрутизаци",
    "инициализаци",
    "оптимизаци",
    "оптимизиру",
    "миграци",
    "синхронизаци",
    "синхронизиру",
    "развертывани",
    "архивировани",
    "буферизаци",
    "транзакци",
    "сериализаци",
    "десериализаци",
    "компиляци",
    "валидаци",
    # lifecycle / transport / support / overlap
    "запуска",
    "останавлива",
    "переда",
    "поддержива",
    "пересека",
    # doc vocabulary that names things, not actions (значения, поведение…)
    "значени",
    "предложени",
    "поведени",
    "назначени",
    "попадани",
    "срабатыва",
    "снижени",
    "падени",
    # participles / short passives typical for docs (deprecated, allowed, expected…)
    "устаревш",
    "допустим",
    "ожидаем",
    "встроенн",
    "настроен",
    "задокументирован",
    "зарегистрирован",
    "сохранен",
    "загружен",
    "скачан",
    "обновлен",
    "установлен",
    "удален",
    "добавлен",
    "изменен",
    "создан",
    "сгенерирован",
    "получен",
    "отправлен",
    "преобразован",
    "проверен",
    "протестирован",
    "развернут",
    "сконфигурирован",
    "активирован",
    "инициализирован",
    "перезапущен",
    "завершен",
    "заблокирован",
    "разблокирован",
    "авторизован",
    "аутентифицирован",
    "инсталлирован",
    "описан",
    "определен",
    "указан",
    "задан",
    "включен",
    "выключен",
    "ограничен",
    "отсортирован",
    "отфильтрован",
    "извлечен",
    "применен",
    "вызываем",
    "возвращаем",
    "предоставляем",
    "требуем",
    "выполняем",
)

# gerunds
GERUND_RE = re.compile(r"\b[а-яё]{3,}(?:ывая|ивая|уя|юя|авши|ивши|вшись|ясь|аясь|уясь)\b", re.I)

# passive: reflexive -ся present/past + short participles
PASSIVE_RE = re.compile(r"\b[а-яё]{3,}(?:ется|ются|ался|алась|алось|ались|ится|ятся)\b", re.I)
SHORT_PASSIVE_RE = re.compile(
    r"\b(?:был[аио]?|будет|будут|быть)\s+[а-яё]{3,}(?:ан|ана|ано|аны|ен|ена|ено|ены|т|та|то|ты)\b",
    re.I,
)

WORD_RE = re.compile(r"[А-Яа-яЁёA-Za-z0-9][А-Яа-яЁёA-Za-z0-9'’\-/]*")
GEN_NOUN_RE = re.compile(
    r"\b[а-яё]{4,}(?:ия|ии|ов|ей|ам|ах|ями|ости|ения|ания)\s+"
    r"[а-яё]{4,}(?:ия|ии|ов|ей|ам|ах|ями|ости|ения|ания)\s+"
    r"[а-яё]{4,}(?:ия|ии|ов|ей|ам|ах|ями|ости|ения|ания)\b",
    re.I,
)

# --- markup that must not be scored -------------------------------------------

FRONTMATTER_RE = re.compile(r"\A---\r?\n.*?\r?\n---\r?\n", re.S)
IGNORE_RE = re.compile(r"<!--\s*anti-slop:\s*off\s*-->.*?<!--\s*anti-slop:\s*on\s*-->", re.S | re.I)
# Inline overrule for the line it sits on: <!-- anti-slop: ignore clerical, all -->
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
    and HTML comments are not prose, so scoring them adds noise.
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
        s = re.sub(r"^\s*(?:[-*+•]|\d+[.)])\s+", "", s)
        if not s:
            continue
        for p in re.split(r"(?<=[.!?])\s+", s):
            p = p.strip()
            if p:
                out.append(p)
    return out


def wc(s):
    return len(WORD_RE.findall(s))


def _fold(s):
    return s.lower().replace("ё", "е")


def phrase_matches(text, phrases):
    """Return [(phrase, span)], charging each span once (issue #18).

    Two lexicon entries can cover the same span: the lists carry both
    spellings of a yo-phrase, which the folding above makes identical, and
    they carry short phrases nested inside longer ones. Matching
    longest-first and skipping a span already taken keeps one span worth
    one violation.
    """
    low = _fold(text)
    found, taken = [], []
    for ph in sorted(phrases, key=len, reverse=True):
        pat = r"(?<![а-яa-z])" + re.escape(_fold(ph)) + r"(?![а-яa-z])"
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
    ("clerical", CLERICAL),
    ("marketing", MARKETING),
    ("ai_slop", AI_SLOP),
    ("hedge", HEDGE),
)

# The slop bucket of the score split (issue #2). Every other category is
# controlled-language: correct for manuals, advisory for prose.
SLOP_CATEGORIES = tuple(cat for cat, _ in PHRASE_GROUPS)

# Rule ids in _OFF are dropped from counts, findings and the gate.
# Populated by --off on the CLI and by the wrapper config in-process.
_OFF: set = set()


def categorised_matches(text, groups=PHRASE_GROUPS):
    """Return [(category, phrase, span)], one charge per span (issue #21).

    phrase_matches() guards one list at a time, so a short entry in one
    list and the longer phrase containing it in another would each fire on
    the same words. Scanning the lists together, longest phrase first,
    keeps the count honest whichever list an entry sits in. A tie goes to
    the earlier group; LexiconIntegrity keeps ties hypothetical.
    """
    low = _fold(text)
    pairs = [(cat, ph) for cat, phrases in groups for ph in phrases]
    pairs.sort(key=lambda cp: len(cp[1]), reverse=True)
    found, taken = [], []
    for cat, ph in pairs:
        pat = r"(?<![а-яa-z])" + re.escape(_fold(ph)) + r"(?![а-яa-z])"
        for m in re.finditer(pat, low):
            start, end = m.span()
            if any(start >= s and end <= e for s, e in taken):
                continue
            taken.append((start, end))
            found.append((cat, ph, (start, end)))
    found.sort(key=lambda f: f[2][0])
    return found


def _tech(word):
    """True if the (folded) word belongs to the technical-register allowlist."""
    w = _fold(word)
    return any(w.startswith(stem) for stem in TECHNICAL_STEMS)


def _morph_count(regex, text, stop=None):
    """Morphological violations, minus lexicalized stops and technical terms."""
    n = 0
    for m in regex.finditer(text):
        word = m.group(0)
        if stop is not None and word.lower().startswith(stop):
            continue
        if _tech(word):
            continue
        n += 1
    return n


def _participle_count(text):
    """Participle matches minus lexicalized -щий adjectives (issue #14)
    and technical-register participles (issue #33)."""
    return _morph_count(PARTICIPLE_RE, text, PARTICIPLE_STOP)


MIN_RATE_WORDS = 25


def lint(text):
    text = preprocess(text)
    sents = sentences(text)
    words = sum(wc(s) for s in sents) or 1
    # Rates need a denominator floor: one violation in a 4-word snippet
    # would otherwise score 25/100w. Counts stay raw.
    rate = max(words, MIN_RATE_WORDS)

    v = {}
    v["long_sentence(>20w)"] = sum(1 for s in sents if wc(s) > 20)
    v["semicolon"] = text.count(";")
    v["passive_reflexive"] = _morph_count(PASSIVE_RE, text)
    v["passive_short"] = _morph_count(SHORT_PASSIVE_RE, text)
    v["participle"] = _participle_count(text)
    v["gerund"] = _morph_count(GERUND_RE, text)
    v["nominalization"] = _morph_count(NOMINAL_RE, text)
    v["noun_chain(3+)"] = len(GEN_NOUN_RE.findall(text))
    cm = categorised_matches(text)
    ch = [ph for cat, ph, _ in cm if cat == "clerical"]
    mh = [ph for cat, ph, _ in cm if cat == "marketing"]
    ah = [ph for cat, ph, _ in cm if cat == "ai_slop"]
    v["clerical"] = len(ch)
    v["marketing"] = len(mh)
    v["ai_slop"] = len(ah)
    v["hedge"] = sum(1 for cat, _, _ in cm if cat == "hedge")

    paras = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    v["long_paragraph(>6s)"] = sum(1 for p in paras if len(sentences(p)) > 6)

    for rule in _OFF:
        v.pop(rule, None)

    total = sum(v.values())
    slop = sum(v.get(cat, 0) for cat in SLOP_CATEGORIES)
    typo = {
        "straight_quotes": text.count('"'),
        "hyphen_as_dash": len(re.findall(r"\s-\s", text)),
        "em_dash": text.count("—"),
    }
    return {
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
        "typography": typo,
        "longest_sentence_words": max((wc(s) for s in sents), default=0),
        "sample_clerical": list(dict.fromkeys(ch))[:8],
        "sample_marketing": list(dict.fromkeys(mh))[:8],
        "sample_ai_slop": list(dict.fromkeys(ah))[:8],
    }


SUGGEST = {
    "long_sentence(>20w)": "Разбейте на фразы до 20 слов.",
    "semicolon": "Поставьте точку. Одна фраза — одна мысль.",
    "passive_reflexive": "Назовите исполнителя. Активный залог.",
    "passive_short": "Назовите исполнителя. Активный залог.",
    "participle": "Замените причастие на глагол или придаточное.",
    "gerund": "Замените деепричастие на второе сказуемое.",
    "nominalization": "Используйте глагол вместо отглагольного существительного.",
    "noun_chain(3+)": "Разорвите цепочку родительных падежей.",
    "clerical": "Уберите канцелярит. Напишите просто.",
    "marketing": "Удалите или дайте цифру, которая это доказывает.",
    "ai_slop": "Удалите штамп.",
    "hedge": "Сформулируйте факт или условие.",
    "long_paragraph(>6s)": "Разбейте абзац: не более 6 фраз.",
}

# Severity answers the question a rate cannot: is this finding disqualifying
# on its own? Only two categories reach "major", and both are information
# loss rather than taste - filler that carries no bits and marks the text as
# machine-written, and an adjective asserting a quality nobody measured.
# Канцелярит stays minor on purpose: it is the bulk of the Russian problem
# (RESULTS.md) and a veto that fires on every bureaucratic stem gets switched
# off, so it belongs to the rate. The tier names match the English pack;
# tests/test_severity_gate.py asserts the two scales agree.
SEVERITY = {
    "long_sentence(>20w)": "minor",
    "semicolon": "minor",
    "passive_reflexive": "minor",
    "passive_short": "minor",
    "participle": "minor",
    "gerund": "minor",
    "nominalization": "minor",
    "noun_chain(3+)": "minor",
    "clerical": "minor",
    "marketing": "major",
    "ai_slop": "major",
    "hedge": "minor",
    "long_paragraph(>6s)": "note",
}
# Ascending. --max-severity names the highest tier a run tolerates, so
# "--max-severity minor" fails on a major finding and nothing below it.
SEVERITY_ORDER = ("note", "minor", "major")


def severity_of(category):
    """The tier for a diagnostics category."""
    return SEVERITY.get(category, "minor")

REPLACE = {
    "осуществлять": "делать",
    "осуществляется": "идёт",
    "осуществление": "работа",
    "является": "— (тире или прямое сказуемое)",
    "являются": "— (тире или прямое сказуемое)",
    "представляет собой": "— (тире)",
    "в целях": "чтобы",
    "с целью": "чтобы",
    "для того чтобы": "чтобы",
    "в случае если": "если",
    "в случае, если": "если",
    "при наличии": "если есть",
    "при отсутствии": "если нет",
    "в настоящее время": "сейчас",
    "на сегодняшний день": "сейчас",
    "в данный момент": "сейчас",
    "данный": "этот",
    "данного": "этого",
    "данной": "этой",
    "вышеуказанный": "названный выше",
    "путем": "через",
    "посредством": "через",
    "ввиду того что": "потому что",
    "в связи с тем что": "потому что",
    "производить": "делать",
    "реализовывать": "делать",
    "произвести": "сделать",
    "осуществить": "сделать",
    "в настоящий момент": "сейчас",
}


def _phrase_hits(text, phrases, lineno, category, out):
    for ph, _span in phrase_matches(text, phrases):
        rep = REPLACE.get(_fold(ph))
        sug = f"Напишите «{rep}»." if rep else SUGGEST[category]
        out.append((lineno, category, ph, sug))


def _categorised_hits(text, lineno, out):
    """Построчные находки по спискам: один спан — одно нарушение."""
    for cat, ph, _span in categorised_matches(text):
        rep = REPLACE.get(_fold(ph))
        sug = f"Напишите «{rep}»." if rep else SUGGEST[cat]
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
    fm_end = 0
    if FRONTMATTER_RE.match(text):
        m = re.search(r"\r?\n---\r?\n", text[4:])
        if m:
            fm_end = text.count("\n", 0, 4 + m.end())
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
        s = re.sub(r"^\s*(?:[-*+•]|\d+[.)])\s+", "", s)
        if not s:
            if para_start is not None and para_sents > 6:
                out.append(
                    (
                        para_start,
                        "long_paragraph(>6s)",
                        f"{para_sents} фраз",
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
                        f"{wc(p)} слов: " + (p[:47] + "..." if len(p) > 50 else p),
                        SUGGEST["long_sentence(>20w)"],
                    )
                )
        for _ in re.finditer(";", s):
            out.append((i, "semicolon", ";", SUGGEST["semicolon"]))
        for cre, cat in (
            (PASSIVE_RE, "passive_reflexive"),
            (SHORT_PASSIVE_RE, "passive_short"),
            (PARTICIPLE_RE, "participle"),
            (GERUND_RE, "gerund"),
            (NOMINAL_RE, "nominalization"),
            (GEN_NOUN_RE, "noun_chain(3+)"),
        ):
            for m in cre.finditer(s):
                if cre is PARTICIPLE_RE and m.group(0).lower().startswith(PARTICIPLE_STOP):
                    continue
                if _tech(m.group(0)):
                    continue
                out.append((i, cat, m.group(0), SUGGEST[cat]))
        _categorised_hits(s, i, out)
    if para_start is not None and para_sents > 6:
        out.append(
            (
                para_start,
                "long_paragraph(>6s)",
                f"{para_sents} фраз",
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
    # error: читатель поступит по тексту неправильно (маркетинговое утверждение,
    # которого текст не подтверждает). warning: текст понятен, но тяжёл.
    # note не ставится: вывод --excess не входит в балл и в SARIF не попадает.
    "marketing_language": "error",
    "long_sentence": "warning",
    "long_paragraph": "warning",
    "passive_voice": "warning",
    "nominalization": "warning",
    "gerund": "warning",
    "clerical_phrase": "warning",
    "ai_slop": "warning",
}


def rule_level(rule_id):
    """Уровень SARIF для правила. Неизвестное правило гейтит как warning."""
    return LEVELS.get(rule_id, "warning")


def format_sarif(name, r, text, only):
    """Форматировать результаты как SARIF 2.1.0 для интеграции с enterprise инструментами."""
    # Определить правила на основе категорий нарушений
    rules = [
        {
            "id": "nominalization",
            "name": "Номинализация",
            "shortDescription": {
                "text": "Ненужная номинализация (например, 'реализация' вместо 'реализовать')"
            },
            "helpUri": "https://gitlab.com/ameobius-ai/anti-slop-kit/-/blob/main/ru/SKILL.md",
        },
        {
            "id": "passive_voice",
            "name": "Пассивный залог",
            "shortDescription": {
                "text": "Конструкция пассивного залога (например, 'обрабатывается' вместо 'обрабатывает')"
            },
            "helpUri": "https://gitlab.com/ameobius-ai/anti-slop-kit/-/blob/main/ru/SKILL.md",
        },
        {
            "id": "long_sentence",
            "name": "Длинное предложение",
            "shortDescription": {"text": "Предложение превышает 20 слов"},
            "helpUri": "https://gitlab.com/ameobius-ai/anti-slop-kit/-/blob/main/ru/SKILL.md",
        },
        {
            "id": "clerical_phrase",
            "name": "Канцеляризм",
            "shortDescription": {"text": "Канцелярская фраза (например, 'в целях' вместо 'чтобы')"},
            "helpUri": "https://gitlab.com/ameobius-ai/anti-slop-kit/-/blob/main/ru/SKILL.md",
        },
        {
            "id": "marketing_language",
            "name": "Маркетинговый язык",
            "shortDescription": {"text": "Маркетинговые слова, не несущие технической ценности"},
            "helpUri": "https://gitlab.com/ameobius-ai/anti-slop-kit/-/blob/main/ru/SKILL.md",
        },
        {
            "id": "ai_slop",
            "name": "AI slop",
            "shortDescription": {"text": "Типичные фразы-наполнители, генерируемые ИИ"},
            "helpUri": "https://gitlab.com/ameobius-ai/anti-slop-kit/-/blob/main/ru/SKILL.md",
        },
        {
            "id": "gerund",
            "name": "Деепричастие",
            "shortDescription": {"text": "Избыточное использование деепричастных оборотов"},
            "helpUri": "https://gitlab.com/ameobius-ai/anti-slop-kit/-/blob/main/ru/SKILL.md",
        },
    ]

    for rule in rules:
        rule["defaultConfiguration"] = {"level": rule_level(rule["id"])}

    # Построить результаты из findings
    results = []
    if text is not None:
        for line_num, cat, match, sug in select(diagnostics(text), only):
            # Map category to rule index
            rule_id = cat.replace("(>20w)", "").replace("(>6s)", "")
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
    max_severity=None,
):
    if not files:
        stdin_text = sys.stdin.read()
        return report(
            "<stdin>",
            lint(stdin_text),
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
            f, lint(text), as_json, max_score, explain, fmt, text, breakdown, only, max_severity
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
    breakdown, only = False, None
    _OFF.clear()
    max_severity = None
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--json":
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
    return run(files, as_json, max_score, explain, fmt, breakdown, only, max_severity)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))


# === АНАЛИЗ СТРУКТУРЫ MARKDOWN ===

# === MARKDOWN STRUCTURE AND CODE COMMENT CHECKS (shared engine) ===
# The engine lives in tools/aslint/doc_checks.py (W5.3); this file keeps
# the Russian messages and patterns as data. The zero-argument
# constructors are part of the tested API, hence the thin subclasses.

MD_MSGS = {
    "heading_jump": "Заголовок прыгает с H{prev_level} на H{level}",
    "section_long": "Раздел содержит {length} строк (макс 30)",
    "section_short": "Раздел содержит только {length} строку(и)",
    "section_long_final": "Последний раздел содержит {length} строк (макс 30)",
    "code_no_lang": "Блок кода без указания языка",
    "long_list": "Длинный список из {list_count} элементов",
    "long_list_end": "Длинный список из {list_count} элементов в конце",
    "list_starts": "Список начинается здесь",
}

CC_MSGS = {
    "low_ratio": "Очень низкое соотношение комментариев ({ratio:.1%})",
    "high_ratio": "Очень высокое соотношение комментариев ({ratio:.1%})",
    "ratio_text": "{comment_lines} комментариев, {code_lines} кода",
    "todo": "TODO в комментарии (отслеживайте в issues)",
    "what_not_why": "Комментарий объясняет ЧТО, а не ПОЧЕМУ",
}

OBVIOUS_PATTERNS = [
    (
        r"#\s*инкремент\s*(счётчик\w*|счетчик\w*|переменн\w*|i|j|k)\s*$",
        "очевидно: инкремент",
    ),
    (r"#\s*вернуть\s*(значение\w*|результат\w*)\s*$", "очевидно: вернуть"),
    (
        r"//\s*инкремент\s*(счётчик\w*|счетчик\w*|переменн\w*|i|j|k)\s*$",
        "очевидно: инкремент",
    ),
    (r"//\s*вернуть\s*(значение\w*|результат\w*)\s*$", "очевидно: вернуть"),
]

WHAT_PATTERNS = [
    r"#\s*(эта\s+)?(функция|метод|цикл)\s+(делает|возвращает|проверяет)",
    r"#\s*(эта\s+)?(переменн|поле)\s+(содержит|хранит)",
    r"//\s*(эта\s+)?(функция|метод|цикл)\s+(делает|возвращает|проверяет)",
    r"//\s*(эта\s+)?(переменн|поле)\s+(содержит|хранит)",
]


class MarkdownStructureAnalyzer(_MarkdownStructureAnalyzerBase):
    """Russian locale binding for the shared markdown analyzer."""

    def __init__(self):
        super().__init__(MD_MSGS)


class CodeCommentAnalyzer(_CodeCommentAnalyzerBase):
    """Russian locale binding for the shared code-comment analyzer."""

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
