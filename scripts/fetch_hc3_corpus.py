"""Fetch a labeled AI/human corpus from HC3 for the detection benchmark.

HC3 (Hello-SimpleAI/HC3 on Hugging Face, Hello-SimpleAI/HC3-Challenge)
pairs human and ChatGPT answers to the same questions. License:
CC BY-NC-SA 4.0 - the corpus is for measurement only; do not commit it
to this repository (MIT). The benchmark records the numbers, not the
texts.

Deterministic: pages the datasets-server rows API from offset 0 in
order, takes for each question the first ChatGPT answer and the longest
human answer that pass the word filter, and stops at --per-class. No
randomness, so the same arguments produce the same corpus.

Usage:
    python3 scripts/fetch_hc3_corpus.py --out corpus.jsonl
    python3 scripts/fetch_hc3_corpus.py --out corpus.jsonl --per-class 250 --min-words 40

Output: JSONL, one {"id", "label", "text"} per line, label ai | human.
Exit codes: 0 written, 2 could not reach the API or empty result.
Standard library only.
"""

import argparse
import json
import sys
import urllib.request

API = (
    "https://datasets-server.huggingface.co/rows"
    "?dataset=Hello-SimpleAI%2FHC3&config=all&split=train&offset={offset}&length=100"
)


def fetch_page(offset, timeout=30):
    """One page of HC3 rows: a list of {row: {...}} dicts."""
    with urllib.request.urlopen(API.format(offset=offset), timeout=timeout) as resp:
        payload = json.load(resp)
    return payload.get("rows", [])


def _word_count(text):
    return len(text.split())


def corpus_rows(pages, per_class, min_words):
    """Turn HC3 pages into balanced {"id", "label", "text"} rows."""
    out = {"ai": [], "human": []}
    for page in pages:
        for item in page:
            row = item.get("row", {})
            rid = str(row.get("id", ""))
            answers = row.get("chatgpt_answers") or []
            if out["ai"] and len(out["ai"]) >= per_class:
                ai = None
            else:
                ai = next((a for a in answers if _word_count(a) >= min_words), None)
            humans = row.get("human_answers") or []
            human = max(humans, key=_word_count) if humans else None
            if human is not None and _word_count(human) < min_words:
                human = None
            if ai is not None and len(out["ai"]) < per_class:
                out["ai"].append({"id": rid, "label": "ai", "text": ai.strip()})
            if human is not None and len(out["human"]) < per_class:
                out["human"].append({"id": rid, "label": "human", "text": human.strip()})
            if all(len(v) >= per_class for v in out.values()):
                return out
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True, help="output JSONL path")
    parser.add_argument("--per-class", type=int, default=250)
    parser.add_argument("--min-words", type=int, default=40)
    parser.add_argument("--max-offset", type=int, default=24000, help="stop paging here")
    args = parser.parse_args(argv)

    pages, offset = [], 0
    while offset < args.max_offset:
        try:
            page = fetch_page(offset)
        except OSError as exc:
            print(f"cannot reach the datasets API at offset {offset}: {exc}", file=sys.stderr)
            return 2
        if not page:
            break
        pages.append(page)
        selected = corpus_rows(pages, args.per_class, args.min_words)
        if all(len(v) >= args.per_class for v in selected.values()):
            break
        offset += len(page)

    rows = corpus_rows(pages, args.per_class, args.min_words)
    if not rows["ai"] or not rows["human"]:
        print("no usable rows fetched", file=sys.stderr)
        return 2
    with open(args.out, "w", encoding="utf-8") as fh:
        for label in ("ai", "human"):
            for row in rows[label]:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"corpus written: {args.out} (ai={len(rows['ai'])} human={len(rows['human'])})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
