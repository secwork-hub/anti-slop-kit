"""aslint CLI entry point for pyproject console scripts.

Dispatches to the lint tool by default; `--rewrite`, `--transmit-check` and
`--sanitize` route to the sibling tools so a single binary (aslint /
anti-slop-check) covers the kit. `--version` answers with every
rulepack's id, version, calibration date, and target. `--mcp` starts
the stdio MCP server; `--pre-tool` runs the write-time hook gate on a
PreToolUse payload from stdin.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from typing import Any

from . import lint_tool, mcp_server, pre_tool, rewrite_tool, sanitize_tool, transmit_check
from .common import LINTERS  # one source of truth for the linter list


def _rulepacks() -> dict[str, dict[str, Any]]:
    """RULEPACK from each language linter, keyed by pack id.

    Iterates common.LINTERS so a sixth language shows up in --version
    the moment it is registered there. Linters that are not on disk
    (a non-editable wheel ships only the tools package) are skipped.
    """
    packs: dict[str, dict[str, Any]] = {}
    for linter_path in LINTERS.values():
        if not linter_path.exists():
            continue
        name = "rulepack_" + linter_path.stem.replace("-", "_")
        spec = importlib.util.spec_from_file_location(name, linter_path)
        if spec is None or spec.loader is None:
            continue
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        packs[module.RULEPACK["id"]] = module.RULEPACK
    return packs


def _print_version(as_json: bool) -> int:
    """The kit version: every rulepack's id, version, calibration date,
    and target."""
    packs = _rulepacks()
    if as_json:
        print(json.dumps({"rulepacks": packs}, ensure_ascii=False, sort_keys=True))
        return 0
    if not packs:
        print("anti-slop-kit: no rulepacks found in this installation")
        print("the language linters ship in the source tree; install")
        print("editable (pip install -e .) to lint with them")
        return 0
    print("anti-slop-kit")
    for pid in sorted(packs):
        pack = packs[pid]
        print(f"  {pid} {pack['version']} calibrated {pack['calibrated']}" f" - {pack['target']}")
    return 0


def main() -> int:
    argv = sys.argv[1:]
    if argv and argv[0] == "--version":
        return _print_version("--json" in argv[1:])
    if argv and argv[0] == "--rewrite":
        return rewrite_tool.main(argv[1:])
    if argv and argv[0] == "--transmit-check":
        return transmit_check.main(argv[1:])
    if argv and argv[0] == "--mcp":
        return mcp_server.main(argv[1:])
    if argv and argv[0] == "--pre-tool":
        return pre_tool.main(argv[1:])
    if argv and argv[0] == "--sanitize":
        return sanitize_tool.main(argv[1:])
    return lint_tool.main(argv)


if __name__ == "__main__":
    sys.exit(main())
