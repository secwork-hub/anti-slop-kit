"""Detection benchmark: kit signals vs naive baselines on labeled text.

W4.1 of the 2026-09 plan. Deep-research (2026-09-04) found no offline
competitor for prose slop, so the benchmark measures the kit's own
layers against the naive approaches users reach for first: banned
wordlists. Every signal scores a text higher = more AI-like; the
harness reports AUROC (rank separation), the detection rate at a fixed
10% false-positive budget, per-class means, and coverage (signals are
None on short texts; those are excluded per-signal, not imputed).

Corpus: JSONL, one {"id", "label", "text"} per line, label ai | human.
scripts/fetch_hc3_corpus.py builds one from HC3 (ChatGPT vs human
answers; CC BY-NC-SA - measure, do not commit). HC3 is GPT-3.5-era:
treat separation on it as a floor, not a ceiling, for the 2024-2026
models the rulepacks target.

Usage:
    python3 evals/benchmark.py --corpus corpus.jsonl
    python3 evals/benchmark.py --corpus corpus.jsonl --out bench.md

Standard library only. Scores are facts: publish them as measured.
"""

import argparse
import importlib.util
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # tools.aslint imports when run as a script

from tools.aslint.model_signatures import model_signatures  # noqa: E402
from tools.aslint.prose_signals import prose_signals  # noqa: E402


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_en = _load("en/ste-lint.py", "bench_en_ste_lint")
_run = _load("evals/run.py", "bench_evals_run")


def _banlist_words():
    """The en banlist from evals/run.py - one source of truth."""
    text = _run.BANLIST["en"]
    tail = text.split("phrases:", 1)[-1].rstrip(".")
    return tuple(w.strip() for w in tail.split(",") if w.strip())


BANLIST = _banlist_words()

# GPTZero-reported markers, via docs/llm-slop-signatures.md (community-
# sourced 2026): the list a naive user greps for.
GPTZERO_MARKERS = (
    "delve",
    "tapestry",
    "realm",
    "leverag",
    "foster",
    "multifaceted",
    "testament",
    "underscor",
    "showcasing",
    "in today's fast-paced world",
)


def _hits_per100w(text, phrases):
    words = max(len(re.findall(r"\w+", text)), 1)
    hits = 0
    for phrase in phrases:
        hits += len(re.findall(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", text, re.I))
    return round(hits * 100.0 / words, 3)


def s_rulepack_total(text):
    """The en rulepack score: violations per 100 words."""
    return _en.lint(text)["total_per100w"]


def s_kobak_tier1(text):
    return _en.excess_vocabulary(text)["tier1_per100w"]


def s_kobak_tier2(text):
    return _en.excess_vocabulary(text)["tier2_per100w"]


def s_burstiness(text):
    """1.0 = uniform sentence rhythm (LLM-like)."""
    return prose_signals(text)["burstiness"]


def s_starter_repetition(text):
    return prose_signals(text)["starter_repetition"]


def s_staccato(text):
    return prose_signals(text)["staccato_punchlines"]


def s_em_dash(text):
    return prose_signals(text)["em_dash_per_1000w"]


def s_list_ratio(text):
    return prose_signals(text)["list_ratio"]


def s_signature_claude(text):
    """Matched Claude-4.x signature patterns (0-4)."""
    return model_signatures(text)["claude-4"]["matched"]


def s_banlist(text):
    return _hits_per100w(text, BANLIST)


def s_gptzero_markers(text):
    return _hits_per100w(text, GPTZERO_MARKERS)


SIGNALS = (
    ("rulepack_total", s_rulepack_total, "kit: en rulepack violations/100w"),
    ("kobak_tier1", s_kobak_tier1, "kit: Kobak tier-1 markers/100w"),
    ("kobak_tier2", s_kobak_tier2, "kit: Kobak tier-2 style words/100w"),
    ("burstiness", s_burstiness, "kit: uniform sentence rhythm"),
    ("starter_repetition", s_starter_repetition, "kit: repeated sentence heads"),
    ("staccato_punchlines", s_staccato, "kit: staccato punchline stacks"),
    ("em_dash", s_em_dash, "kit: em-dashes/1000w"),
    ("list_ratio", s_list_ratio, "kit: list-item lines share"),
    ("signature_claude", s_signature_claude, "kit: Claude-4.x signature matches"),
    ("banlist", s_banlist, "baseline: evals banlist hits/100w"),
    ("gptzero_markers", s_gptzero_markers, "baseline: GPTZero markers/100w"),
)


def auroc(scores, labels):
    """Rank AUROC; labels 1 = AI. Ties share average ranks. None-free."""
    pairs = sorted((s, lab) for s, lab in zip(scores, labels) if s is not None)
    n1 = sum(1 for _s, lab in pairs if lab == 1)
    n0 = len(pairs) - n1
    if not n1 or not n0:
        return None
    rank_sum, i = 0.0, 0
    while i < len(pairs):
        j = i
        while j + 1 < len(pairs) and pairs[j + 1][0] == pairs[i][0]:
            j += 1
        avg_rank = (i + j) / 2.0 + 1.0  # 1-based average rank of the tie block
        rank_sum += sum(avg_rank for _s, lab in pairs[i : j + 1] if lab == 1)
        i = j + 1
    u = rank_sum - n1 * (n1 + 1) / 2.0
    return round(u / (n1 * n0), 4)


def detection_at_fpr(ai_scores, human_scores, fpr=0.10):
    """Detection rate at <= fpr false positives.

    The threshold is the lowest human score whose false-positive rate
    stays within budget (the most permissive valid one). When no human
    score qualifies - e.g. over 90% of humans score 0.0, so any flag
    floods - the only valid operating point is "flag nothing": TPR 0.
    """
    human = sorted(s for s in human_scores if s is not None)
    ai = [s for s in ai_scores if s is not None]
    if not human or not ai:
        return None, None
    for threshold in sorted(set(human)):
        fp = sum(1 for s in human if s >= threshold) / len(human)
        if fp <= fpr + 1e-9:
            tp = sum(1 for s in ai if s >= threshold) / len(ai)
            return round(tp, 4), round(fp, 4)
    return 0.0, 0.0


def _mean(values):
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 3) if values else None


def rule_counts(text):
    """Per-rule hit counts for one text: {rule id: n} (en rulepack)."""
    counts = {}
    for _line, rule, _match, _advice in _en.diagnostics(text):
        counts[rule] = counts.get(rule, 0) + 1
    return counts


def rules_benchmark(rows):
    """Per-rule separation and false-positive behavior of the en rulepack.

    The signal table aggregates the whole rulepack; this breaks it down
    per rule: mean hits/100w per class, AUROC of the single rule, and
    the flag rate (share of texts with >= 1 hit) per class. The human
    flag rate is the per-rule false-positive rate - what a user gating
    on one rule alone would burn. Sorted worst FP offenders first.
    """
    texts = []
    for row in rows:
        words = _en.lint(row["text"])["words"]
        texts.append((row["label"], words, rule_counts(row["text"])))
    rules = sorted({rule for _label, _words, counts in texts for rule in counts})
    n = {"ai": 0, "human": 0}
    # every text scores every rule (0.0 when it does not fire): means and
    # AUROC are computed over the whole class, not only over firing texts
    per_rule = {rule: {"ai": [], "human": [], "ai_flag": 0, "human_flag": 0} for rule in rules}
    for label, words, counts in texts:
        n[label] += 1
        for rule in rules:
            count = counts.get(rule, 0)
            slot = per_rule[rule]
            slot[label].append(count * 100.0 / words if words else 0.0)
            if count:
                slot[label + "_flag"] += 1
    results = []
    for rule, slot in per_rule.items():
        scores = slot["ai"] + slot["human"]
        labels = [1] * len(slot["ai"]) + [0] * len(slot["human"])
        results.append(
            {
                "rule": rule,
                "mean_ai": _mean(slot["ai"]),
                "mean_human": _mean(slot["human"]),
                "auc": auroc(scores, labels),
                "ai_flag": slot["ai_flag"] / n["ai"] if n["ai"] else None,
                "human_flag": slot["human_flag"] / n["human"] if n["human"] else None,
            }
        )
    results.sort(key=lambda r: (-(r["human_flag"] or 0), -(r["mean_human"] or 0)))
    return results


def render_rules_markdown(results, corpus_name, n_rows):
    lines = [
        "| rule | mean AI /100w | mean human /100w | AUROC | AI flagged | human flagged |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        auc = "n/a" if r["auc"] is None else f"{r['auc']:.3f}"
        ai_flag = "n/a" if r["ai_flag"] is None else f"{r['ai_flag']:.1%}"
        human_flag = "n/a" if r["human_flag"] is None else f"{r['human_flag']:.1%}"
        lines.append(
            f"| `{r['rule']}` | {r['mean_ai']} | {r['mean_human']} | {auc} "
            f"| {ai_flag} | {human_flag} |"
        )
    return (
        "\n".join(lines)
        + f"\n\n(corpus: {corpus_name}, {n_rows} texts; per-rule view of the en rulepack)\n"
    )


def load_corpus(path):
    """JSONL rows {"id", "label", "text"}; label ai | human."""
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            if row.get("label") in ("ai", "human") and row.get("text", "").strip():
                rows.append(row)
    return rows


def run_benchmark(rows, signals=SIGNALS):
    """Measure every signal: AUROC, TPR@FPR10, means, coverage."""
    results = []
    labels = [1 if r["label"] == "ai" else 0 for r in rows]
    for name, fn, description in signals:
        scores = []
        defined = 0
        for row in rows:
            try:
                score = fn(row["text"])
            except Exception:  # a signal must never break the benchmark
                score = None
            scores.append(float(score) if score is not None else None)
            defined += score is not None
        defined_labels = [lab for lab, s in zip(labels, scores) if s is not None]
        defined_scores = [s for s in scores if s is not None]
        ai_scores = [s for s, lab in zip(scores, labels) if lab == 1]
        human_scores = [s for s, lab in zip(scores, labels) if lab == 0]
        tpr, actual_fpr = detection_at_fpr(ai_scores, human_scores)
        results.append(
            {
                "name": name,
                "description": description,
                "coverage": round(defined / len(rows), 3) if rows else None,
                "auc": auroc(defined_scores, defined_labels),
                "tpr_at_fpr10": tpr,
                "actual_fpr": actual_fpr,
                "mean_ai": _mean(ai_scores),
                "mean_human": _mean(human_scores),
            }
        )
    results.sort(key=lambda r: (r["auc"] is None, -(r["auc"] or 0)))
    return results


def render_markdown(results, corpus_name, n_rows):
    lines = [
        "| signal | what it measures | AUROC | TPR @ FPR<=10% | actual FPR | mean AI | mean human | coverage |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        auc = "n/a" if r["auc"] is None else f"{r['auc']:.3f}"
        tpr = "n/a" if r["tpr_at_fpr10"] is None else f"{r['tpr_at_fpr10']:.1%}"
        fpr = "n/a" if r["actual_fpr"] is None else f"{r['actual_fpr']:.1%}"
        lines.append(
            f"| `{r['name']}` | {r['description']} | {auc} | {tpr} | {fpr} "
            f"| {r['mean_ai']} | {r['mean_human']} | {r['coverage']:.0%} |"
        )
    return "\n".join(lines) + f"\n\n(corpus: {corpus_name}, {n_rows} texts)\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--corpus", required=True, help="JSONL with id/label/text rows")
    parser.add_argument("--out", default=None, help="write the markdown table here")
    parser.add_argument("--limit", type=int, default=None, help="cap texts per class")
    parser.add_argument(
        "--rules",
        action="store_true",
        help="per-rule breakdown of the en rulepack instead of per-signal",
    )
    args = parser.parse_args(argv)

    rows = load_corpus(args.corpus)
    if args.limit:
        capped, counts = [], {"ai": 0, "human": 0}
        for row in rows:
            if counts[row["label"]] < args.limit:
                capped.append(row)
                counts[row["label"]] += 1
        rows = capped
    if not rows:
        print("corpus is empty", file=sys.stderr)
        return 2
    labels = {r["label"] for r in rows}
    if labels != {"ai", "human"}:
        print(f"corpus needs both classes, got {sorted(labels)}", file=sys.stderr)
        return 2

    if args.rules:
        results = rules_benchmark(rows)
        table = render_rules_markdown(results, pathlib.Path(args.corpus).name, len(rows))
    else:
        results = run_benchmark(rows)
        table = render_markdown(results, pathlib.Path(args.corpus).name, len(rows))
    if args.out:
        pathlib.Path(args.out).write_text(table, encoding="utf-8")
    else:
        print(table)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
