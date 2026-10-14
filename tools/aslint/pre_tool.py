"""pre_tool: a write-time gate — lint the text an agent is about to write.

Reads a PreToolUse JSON payload from stdin ({"tool_name", "tool_input"}),
extracts the proposed prose (Write content, Edit new_string, MultiEdit
edits[].new_string), and lints it. Exit 0 means the write may proceed.
Exit 2 with findings on stderr means a Claude Code-style hook cancels
the tool call and shows the findings to the model.

Only prose files are gated (.md, .mdx, .rst, .txt, .adoc); anything
else passes untouched. Threshold: --max N or the ANTI_SLOP_MAX
environment variable (default 2.0, the CI sample convention).
--lang forces a linter; default is auto-detect.

Malformed payloads fail open (exit 0): a hook must never break an
agent flow over a format drift.

Hook snippet for .claude/settings.json:

    {"matcher": "Write|Edit|MultiEdit", "hooks": [{"type": "command",
      "command": "python3 <repo>/tools/aslint/pre_tool.py"}]}

Stdlib only, like the rest of the kit.
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any

try:  # package import or direct script run
    from tools.aslint.common import lint_text, load_off_rules
except ImportError:
    from common import lint_text, load_off_rules  # type: ignore[no-redef]

PROSE_SUFFIXES = {".md", ".mdx", ".rst", ".txt", ".adoc"}
DEFAULT_MAX = 2.0
LANGS = ("en", "ru", "es", "de", "fr")


def _proposed_text(tool_input: dict[str, Any]) -> str:
    """The text the tool call would add, across Write/Edit/MultiEdit."""
    parts: list[str] = []
    content = tool_input.get("content")
    if isinstance(content, str):
        parts.append(content)
    new_string = tool_input.get("new_string")
    if isinstance(new_string, str):
        parts.append(new_string)
    edits = tool_input.get("edits")
    if isinstance(edits, list):
        parts.extend(
            e["new_string"]
            for e in edits
            if isinstance(e, dict) and isinstance(e.get("new_string"), str)
        )
    return "\n".join(parts)


def _proposed_path(tool_input: dict[str, Any]) -> str:
    path = tool_input.get("file_path") or tool_input.get("path") or ""
    return path if isinstance(path, str) else ""


def gate(
    payload: dict[str, Any],
    max_per100w: float,
    lang: str | None = None,
    off: list[str] | None = None,
) -> int:
    """Lint the proposed prose. Returns the hook exit code."""
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return 0  # nothing we recognise: pass
    path = _proposed_path(tool_input)
    if path and os.path.splitext(path)[1].lower() not in PROSE_SUFFIXES:
        return 0  # not prose: pass
    text = _proposed_text(tool_input)
    if not text.strip():
        return 0
    _, result = lint_text(text, lang, off=off)
    score = result.get("total_per100w", 0.0)
    if score <= max_per100w:
        return 0
    target = path or "<stdin>"
    print(f"anti-slop gate: {target} scores {score:.2f} per 100 words "
          f"(limit {max_per100w:.2f})", file=sys.stderr)
    for f in result.get("findings", [])[:20]:
        print(f"  L{f.get('line')}: {f.get('rule')}: {f.get('match')!r} "
              f"-- {f.get('suggestion')}", file=sys.stderr)
    return 2


def main(argv: list[str]) -> int:
    max_per100w = float(os.environ.get("ANTI_SLOP_MAX", DEFAULT_MAX))
    lang: str | None = None
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--max":
            i += 1
            try:
                max_per100w = float(argv[i])
            except (IndexError, ValueError):
                print("pre_tool: --max needs a number", file=sys.stderr)
                return 2
        elif a == "--lang":
            i += 1
            if i >= len(argv) or argv[i] not in LANGS:
                print("pre_tool: --lang needs en, ru, es, de or fr",
                      file=sys.stderr)
                return 2
            lang = argv[i]
        elif a in ("-h", "--help"):
            print(__doc__)
            return 0
        else:
            print(f"pre_tool: unknown option {a}", file=sys.stderr)
            return 2
        i += 1
    try:
        off = load_off_rules()
    except ValueError as exc:
        print(f"pre_tool: {exc}", file=sys.stderr)
        return 2
    try:
        payload = json.loads(sys.stdin.read())
    except json.JSONDecodeError:
        return 0  # fail open on format drift
    if not isinstance(payload, dict):
        return 0
    return gate(payload, max_per100w, lang, off=off)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
