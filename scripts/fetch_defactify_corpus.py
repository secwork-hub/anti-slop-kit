"""Fetch a labeled AI/human corpus from Defactify (GPT-4o-era).

Defactify_Text_Dataset (Rajarshi-Roy-research, arXiv:2510.22874) pairs
New York Times articles with regenerations by six 2024-era models
(GPT-4o, Qwen-2-72B, Yi-Large, Gemma-2-9B, Mistral-7B, Llama-8B) - two
eras fresher than HC3. The dataset card states no license (verified
2026-09-06: no license tag in the card metadata, no LICENSE file in
the repository). The corpus is for measurement only: do not commit or
redistribute it; publish aggregate statistics, never corpus texts.

Deterministic: pages the datasets-server rows API in order, no
randomness. Tokenizer artifacts ("<end_of_turn>") are stripped from
generation tails - they are leaks, not prose.

Usage:
    python3 scripts/fetch_defactify_corpus.py --out corpus.jsonl
    python3 scripts/fetch_defactify_corpus.py --out corpus.jsonl --models GPT-4o,Yi-Large --per-class 200

Output: JSONL, one {"id", "label", "model", "text"} per line; label
ai | human. Exit codes: 0 written, 2 unreachable or empty.
Standard library only.
"""

import argparse
import json
import re
import sys
import urllib.request

API = (
    "https://datasets-server.huggingface.co/rows"
    "?dataset=Rajarshi-Roy-research%2FDefactify_Text_Dataset"
    "&config=default&split=train&offset={offset}&length=100"
)
HUMAN_LABEL = "Human_Story"
ARTIFACT_RE = re.compile(r"\s*(?:\\n)?\s*<end_of_turn>\s*\\?\Z")


def fetch_page(offset, timeout=30):
    """One page of Defactify rows: a list of {row: {...}} dicts."""
    with urllib.request.urlopen(API.format(offset=offset), timeout=timeout) as resp:
        payload = json.load(resp)
    return payload.get("rows", [])


def clean(text):
    """Strip generation-tail tokenizer artifacts; they are not prose."""
    if not text:
        return ""
    return ARTIFACT_RE.sub("", text).strip()


def corpus_rows(pages, models, per_class, min_words):
    """Balanced {"ai", "human"} rows from the selected AI models."""
    wanted = set(models)
    out = {"ai": [], "human": []}
    for page in pages:
        for item in page:
            row = item.get("row", {})
            text = clean(row.get("Text"))
            label_b = row.get("Label_B", "")
            if len(text.split()) < min_words:
                continue
            if label_b == HUMAN_LABEL and len(out["human"]) < per_class:
                out["human"].append(
                    {
                        "id": f"h{len(out['human'])}",
                        "label": "human",
                        "model": "human",
                        "text": text,
                    }
                )
            elif label_b in wanted and len(out["ai"]) < per_class:
                out["ai"].append(
                    {"id": f"a{len(out['ai'])}", "label": "ai", "model": label_b, "text": text}
                )
            if all(len(v) >= per_class for v in out.values()):
                return out
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True, help="output JSONL path")
    parser.add_argument("--models", default="GPT-4o", help="comma-separated Defactify model labels")
    parser.add_argument("--per-class", type=int, default=200)
    parser.add_argument("--min-words", type=int, default=40)
    parser.add_argument("--max-offset", type=int, default=50000)
    args = parser.parse_args(argv)

    models = [m.strip() for m in args.models.split(",") if m.strip()]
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
        selected = corpus_rows(pages, models, args.per_class, args.min_words)
        if all(len(v) >= args.per_class for v in selected.values()):
            break
        offset += len(page)

    rows = corpus_rows(pages, models, args.per_class, args.min_words)
    if not rows["ai"] or not rows["human"]:
        print("no usable rows fetched", file=sys.stderr)
        return 2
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
