"""Fetch a labeled AI/human corpus from MAGE (GPT-3.5-era scientific prose).

MAGE (yaful/MAGE, arXiv:2305.13242, Apache-2.0) gathers human texts
from ten sources and machine continuations by 27 LLMs. This fetcher
takes the scientific-abstract domain: human arXiv-style abstracts
(src=sci_gen_human) against GPT-3.5-turbo continuations of 30-word
abstract openings (src=sci_gen_machine_continuation_gpt-3.5-trubo -
the dataset's own spelling of "turbo"). Machine texts therefore carry
a short human-written opening: that is the published continuation
protocol, and it makes any measured separation a floor, not a
ceiling. Apache-2.0 allows redistribution, but the corpus stays
uncommitted like the others; the benchmark records numbers, not
texts. Same era as HC3 (GPT-3.5), a new register - the domain rung.

Deterministic: pages the datasets-server filter API in file order, no
randomness. The machine pool holds 96 texts, so --per-class 95 uses
it whole.

Usage:
    python3 scripts/fetch_mage_corpus.py --out corpus.jsonl
    python3 scripts/fetch_mage_corpus.py --out corpus.jsonl --machine gpt-3.5-trubo --per-class 95

Output: JSONL, one {"id", "label", "model", "text"} per line; label
ai | human. Exit codes: 0 written, 2 unreachable or empty.
Standard library only.
"""

import argparse
import json
import sys
import time
import urllib.parse
import urllib.request

DATASET = "yaful/MAGE"
CONFIG = "default"
SPLIT = "test"
HUMAN_SRC = "sci_gen_human"
MACHINE_SRC_PREFIX = "sci_gen_machine_continuation_"


def filter_url(where, offset, length=100):
    """One deterministic filter-API request URL for a src filter."""
    query = urllib.parse.urlencode(
        {
            "dataset": DATASET,
            "config": CONFIG,
            "split": SPLIT,
            "where": where,
            "offset": offset,
            "length": length,
        }
    )
    return f"https://datasets-server.huggingface.co/filter?{query}"


def fetch_page(where, offset, timeout=60, retries=3):
    """One page of filtered rows: a list of {row: {...}} dicts.

    The filter API scans a large split and can be slow or flaky;
    retry with backoff before giving up.
    """
    last_exc = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(filter_url(where, offset), timeout=timeout) as resp:
                payload = json.load(resp)
            return payload.get("rows", [])
        except OSError as exc:
            last_exc = exc
            time.sleep(2 * (attempt + 1))
    raise last_exc


def corpus_rows(pages, per_class, min_words):
    """Balanced {"ai", "human"} rows from sci_gen src values."""
    out = {"ai": [], "human": []}
    for page in pages:
        for item in page:
            row = item.get("row", {})
            src = row.get("src", "")
            text = (row.get("text") or "").strip()
            if len(text.split()) < min_words:
                continue
            if src == HUMAN_SRC and len(out["human"]) < per_class:
                out["human"].append(
                    {
                        "id": f"h{len(out['human'])}",
                        "label": "human",
                        "model": "human",
                        "text": text,
                    }
                )
            elif src.startswith(MACHINE_SRC_PREFIX) and len(out["ai"]) < per_class:
                out["ai"].append(
                    {
                        "id": f"a{len(out['ai'])}",
                        "label": "ai",
                        "model": src[len(MACHINE_SRC_PREFIX) :],
                        "text": text,
                    }
                )
            if all(len(v) >= per_class for v in out.values()):
                return out
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True, help="output JSONL path")
    parser.add_argument("--machine", default="gpt-3.5-trubo", help="continuation model src suffix")
    parser.add_argument("--per-class", type=int, default=95)
    parser.add_argument("--min-words", type=int, default=40)
    parser.add_argument("--max-pages", type=int, default=60)
    args = parser.parse_args(argv)

    machine_src = MACHINE_SRC_PREFIX + args.machine
    pages = []
    try:
        for where in (f"\"src\"='{machine_src}'", f"\"src\"='{HUMAN_SRC}'"):
            offset = 0
            for _ in range(args.max_pages):
                page = fetch_page(where, offset)
                if not page:
                    break
                pages.append(page)
                selected = corpus_rows(pages, args.per_class, args.min_words)
                if all(len(v) >= args.per_class for v in selected.values()):
                    break
                offset += len(page)
    except OSError as exc:
        print(f"cannot reach the datasets API: {exc}", file=sys.stderr)
        return 2

    rows = corpus_rows(pages, args.per_class, args.min_words)
    if not rows["ai"] or not rows["human"]:
        print("no usable rows fetched", file=sys.stderr)
        return 2
    if len(rows["ai"]) != len(rows["human"]):
        print(
            f"note: unbalanced corpus (ai={len(rows['ai'])}, human={len(rows['human'])}); "
            "the machine pool is only 96 texts",
            file=sys.stderr,
        )
    with open(args.out, "w", encoding="utf-8") as fh:
        for label in ("ai", "human"):
            for row in rows[label]:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    ai_models = sorted({r["model"] for r in rows["ai"]})
    print(
        f"corpus written: {args.out} (ai={len(rows['ai'])} from {','.join(ai_models)}, "
        f"human={len(rows['human'])})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
