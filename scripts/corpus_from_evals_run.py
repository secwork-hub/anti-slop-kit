"""Build a benchmark corpus from an evals run plus human reference texts.

The public labeled corpora lag the frontier: HC3 is GPT-3.5-era,
Defactify is GPT-4o-era, and nothing public exists yet for the current
generation. The kit's own evals harness (evals/run.py) generates
current-model text against any OpenAI-compatible endpoint - this
adapter turns such a run into a detection_benchmark corpus, paired
with human-written texts you point it at.

Usage:
    python3 scripts/corpus_from_evals_run.py --run evals/runs/<stamp> \\
        --human-dir path/to/human/docs --out corpus.jsonl [--condition skill]

--run accepts either a run record directory (contains manifest.json and
outputs/*.md) or the plain outputs directory of cell .md files. The
model name comes from manifest.json when present. --condition filters
the evals variants (bare | plain | banlist | skill); default takes all.

Output: JSONL {"id", "label", "model", "text"} - ai rows from the run,
human rows from --human-dir (*.md, recursive) or --human-jsonl.
Exit codes: 0 written, 2 nothing usable found.
Standard library only.
"""

import argparse
import json
import pathlib
import sys


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def load_run_texts(run_dir):
    """(model, [cell texts]) from a run record dir or an outputs dir."""
    run_dir = pathlib.Path(run_dir)
    manifest = _read_json(run_dir / "manifest.json")
    model = manifest.get("model", "unknown")
    outputs = run_dir / "outputs"
    base = outputs if outputs.is_dir() else run_dir
    texts = []
    for path in sorted(base.glob("*.md")):
        text = path.read_text(encoding="utf-8").strip()
        if text:
            texts.append((path.stem, text))
    return model, texts


def load_human_texts(human_dir=None, human_jsonl=None):
    """[("id", text)] from a directory of .md files or a JSONL file."""
    rows = []
    if human_dir:
        for path in sorted(pathlib.Path(human_dir).rglob("*.md")):
            text = path.read_text(encoding="utf-8").strip()
            if text:
                rows.append((path.stem, text))
    if human_jsonl:
        with open(human_jsonl, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                if row.get("text", "").strip():
                    rows.append((str(row.get("id", len(rows))), row["text"].strip()))
    return rows


def build_corpus(run_dir, human_rows, condition=None, min_words=40):
    """Corpus rows for the benchmark: ai cells vs human references."""
    model, cells = load_run_texts(run_dir)
    ai_rows = []
    for cell, text in cells:
        # cell names are task__condition or task__condition__rN
        if condition and f"__{condition}" not in cell:
            continue
        if len(text.split()) < min_words:
            continue
        ai_rows.append({"id": cell, "label": "ai", "model": model, "text": text})
    human_out = [
        {"id": hid, "label": "human", "model": "human", "text": text}
        for hid, text in human_rows
        if len(text.split()) >= min_words
    ]
    return ai_rows, human_out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", required=True, help="evals run dir (or outputs dir)")
    parser.add_argument("--human-dir", default=None, help="directory of human .md texts")
    parser.add_argument("--human-jsonl", default=None, help="JSONL with human texts")
    parser.add_argument(
        "--condition", default=None, help="only this evals variant (bare|plain|banlist|skill)"
    )
    parser.add_argument("--min-words", type=int, default=40)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    if not args.human_dir and not args.human_jsonl:
        print("need --human-dir or --human-jsonl for the human side", file=sys.stderr)
        return 2
    human_rows = load_human_texts(args.human_dir, args.human_jsonl)
    ai_rows, human_out = build_corpus(args.run, human_rows, args.condition, args.min_words)
    if not ai_rows or not human_out:
        print(f"nothing usable: ai={len(ai_rows)} human={len(human_out)}", file=sys.stderr)
        return 2
    with open(args.out, "w", encoding="utf-8") as fh:
        for row in ai_rows + human_out:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"corpus written: {args.out} (ai={len(ai_rows)} human={len(human_out)})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
