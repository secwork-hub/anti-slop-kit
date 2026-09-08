"""lint_file / lint_text: the linters as JSON-returning agent tools.

Usage:
    python3 tools/aslint/lint_tool.py draft.md [more.md ...]
    python3 tools/aslint/lint_tool.py --stdin < draft.md
    python3 tools/aslint/lint_tool.py --lang ru draft.md
    python3 tools/aslint/lint_tool.py --rules path/to/rules.yaml draft.md

Output: one JSON object on stdout. Exit codes: 0 ran, 2 bad arguments
or unreadable input. Language defaults to auto-detect per input
(Cyrillic routes to the Russian linter; en/es/de/fr compete on
function-word markers). Auto-detect adds lang_confidence and, when a
foreign language showed signal but too little to route, lang_warning
naming the --lang override; that warning also goes to stderr so the
English fallback is never silent. An explicit --lang adds neither field.

Importable API: lint_file(path, lang=None), lint_text(text, lang=None).
"""

from __future__ import annotations

import pathlib
import sys
from itertools import repeat
from typing import Any

try:  # package import (tests, harness registry) or direct script run
    from tools.aslint.common import (
        detect_lang_with_confidence,
        emit,
        lint_text,
        run_linter,
    )
    from tools.aslint.custom_rules import (
        CustomRulesError,
        apply_custom_rules,
        find_custom_rules_files,
        load_custom_rules,
        merge_findings,
    )
    from tools.aslint.model_signatures import model_signatures
    from tools.aslint.prose_signals import prose_signals
except ImportError:
    from common import (  # type: ignore[no-redef]
        detect_lang_with_confidence,
        emit,
        lint_text,
        run_linter,
    )
    from custom_rules import (  # type: ignore[no-redef]
        CustomRulesError,
        apply_custom_rules,
        find_custom_rules_files,
        load_custom_rules,
        merge_findings,
    )
    from model_signatures import model_signatures  # type: ignore[no-redef]
    from prose_signals import prose_signals  # type: ignore[no-redef]


def _slim(result: dict[str, Any]) -> dict[str, Any]:
    """Keep the fields an agent acts on. Drop the sample excerpts."""
    keys = (
        "words",
        "sentences",
        "total",
        "total_per100w",
        "slop",
        "cl",
        "slop_per100w",
        "cl_per100w",
        "longest_sentence_words",
        "findings",
        "prose_signals",
        "model_signatures",
    )
    return {k: result[k] for k in keys if k in result}


def _apply_custom_to_result(
    result: dict[str, Any], text: str, custom_rules: list[dict[str, Any]]
) -> dict[str, Any]:
    """Apply custom rules and merge with built-in findings."""
    if not custom_rules:
        return result

    # Get built-in findings
    builtin_findings = result.get("findings", [])

    # Apply custom rules
    custom_findings = apply_custom_rules(text, custom_rules)

    # Merge findings
    merged_findings = merge_findings(builtin_findings, custom_findings)

    # Update result
    result = result.copy()
    result["findings"] = merged_findings

    # Recalculate counts if custom findings were added
    if custom_findings:
        custom_count = len(custom_findings)
        result["custom_rules_count"] = custom_count

    return result


def lint_file(
    path: str, lang: str | None = None, custom_rules: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    """Lint one file. Returns the tool result dict."""
    text = pathlib.Path(path).read_text(encoding="utf-8")
    lang_confidence: float | None = None
    lang_warning: str | None = None
    if lang is None:
        lang, lang_confidence, lang_warning = detect_lang_with_confidence(text)
    result: dict[str, Any] = {
        "ok": True,
        "tool": "lint_file",
        "path": str(path),
        "lang": lang,
        "result": _slim(run_linter(lang, path)),
    }
    if lang_confidence is not None:
        # Auto-detect only: an explicit --lang leaves the output untouched.
        result["lang_confidence"] = lang_confidence
        result["lang_warning"] = lang_warning
    signals = prose_signals(text)
    result["result"]["prose_signals"] = signals
    result["result"]["model_signatures"] = model_signatures(text, prose=signals)

    # Apply custom rules if provided
    if custom_rules:
        result["result"] = _apply_custom_to_result(result["result"], text, custom_rules)

    return result


def lint_text_tool(
    text: str, lang: str | None = None, custom_rules: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    """Lint a string. Same shape as lint_file, path is '<text>'."""
    lang_confidence: float | None = None
    lang_warning: str | None = None
    if lang is None:
        lang, lang_confidence, lang_warning = detect_lang_with_confidence(text)
    used, result = lint_text(text, lang)
    slim = _slim(result)
    signals = prose_signals(text)
    slim["prose_signals"] = signals
    slim["model_signatures"] = model_signatures(text, prose=signals)
    final_result: dict[str, Any] = {
        "ok": True,
        "tool": "lint_text",
        "path": "<text>",
        "lang": used,
        "result": slim,
    }
    if lang_confidence is not None:
        # Auto-detect only: an explicit --lang leaves the output untouched.
        final_result["lang_confidence"] = lang_confidence
        final_result["lang_warning"] = lang_warning

    # Apply custom rules if provided
    if custom_rules:
        final_result["result"] = _apply_custom_to_result(final_result["result"], text, custom_rules)

    return final_result


# Below this many files the loop beats the pool, because starting a process
# pool costs more than linting a handful of short documents. The gate keeps
# the common case -- an agent handing over one draft -- off the pool entirely.
_PARALLEL_MIN_FILES = 16


def _lint_files(
    files: list[str], lang: str | None, custom_rules: list[dict[str, Any]] | None
) -> list[dict[str, Any]]:
    """Lint every file in the order given, pooling only a batch worth pooling.

    Linting is regex work under the GIL, so threads do not help: a thread pool
    measures slower than the loop at every batch size. Processes do help, but
    only once the batch is big enough to repay starting them.

    The caller that clears the gate is pre-commit, which passes every changed
    file in one go and, with --all-files, every document in the tree.

    Results keep the input order either way, and a worker's OSError or
    UnicodeDecodeError is re-raised here in that same order, so main() reports
    exactly the error the loop reported.
    """
    if len(files) < _PARALLEL_MIN_FILES:
        return [lint_file(f, lang, custom_rules) for f in files]

    # Imported here rather than at module scope: concurrent.futures costs more
    # to import than a small batch costs to lint, and small batches are the norm.
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor() as pool:
        return list(pool.map(lint_file, files, repeat(lang), repeat(custom_rules)))


def main(argv: list[str]) -> int:
    lang: str | None = None
    use_stdin = False
    files: list[str] = []
    rules_paths: list[str] = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--stdin":
            use_stdin = True
        elif a == "--lang":
            i += 1
            if i >= len(argv) or argv[i] not in ("en", "ru", "es", "de", "fr"):
                emit({"ok": False, "tool": "lint", "error": "--lang needs en, ru, es, de or fr"})
                return 2
            lang = argv[i]
        elif a == "--rules":
            i += 1
            if i >= len(argv):
                emit({"ok": False, "tool": "lint", "error": "--rules needs a path"})
                return 2
            rules_paths.append(argv[i])
        elif a in ("-h", "--help"):
            print(__doc__)
            return 0
        elif a.startswith("--"):
            emit({"ok": False, "tool": "lint", "error": f"unknown option {a}"})
            return 2
        else:
            files.append(a)
        i += 1

    # Load custom rules if specified or auto-discover
    custom_rules: list[dict[str, Any]] | None = None
    if rules_paths:
        try:
            custom_rules = load_custom_rules(rules_paths)
        except CustomRulesError as e:
            emit({"ok": False, "tool": "lint", "error": f"custom rules error: {e}"})
            return 2
    else:
        # Auto-discover rules files
        discovered = find_custom_rules_files()
        if discovered:
            try:
                custom_rules = load_custom_rules(discovered)
            except CustomRulesError as e:
                emit({"ok": False, "tool": "lint", "error": f"custom rules error: {e}"})
                return 2

    results: list[dict[str, Any]] = []
    try:
        if use_stdin:
            results.append(lint_text_tool(sys.stdin.read(), lang, custom_rules))
        results.extend(_lint_files(files, lang, custom_rules))
    except (OSError, UnicodeDecodeError) as exc:
        emit({"ok": False, "tool": "lint", "error": str(exc)})
        return 2
    if not results:
        emit({"ok": False, "tool": "lint", "error": "give a file or --stdin"})
        return 2

    # An uncertain auto-detect must not pass silently: name the fallback on
    # stderr so a human running the CLI sees English linted a foreign doc.
    for r in results:
        if r.get("lang_warning"):
            print(f"{r.get('path', '<text>')}: {r['lang_warning']}", file=sys.stderr)

    # Add custom rules info to output if used
    output: dict[str, Any] = {"ok": True, "tool": "lint", "results": results}
    if custom_rules:
        output["custom_rules_loaded"] = len(custom_rules)

    emit(output)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
