"""aslint CLI entry point for pyproject console scripts.

Dispatches to the lint tool by default; `--rewrite` and `--transmit-check`
route to the sibling tools so a single binary (aslint /
anti-slop-check) covers the kit. `--version` answers with every
rulepack's id, version, calibration date, and target.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib
import sys

from . import lint_tool, rewrite_tool, transmit_check

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_LINTERS = (
    "en/ste-lint.py",
    "de/de-ste-lint.py",
    "es/es-ste-lint.py",
    "fr/fr-ste-lint.py",
    "ru/ru-ste-lint.py",
)


def _rulepacks():
    """RULEPACK from each language linter, keyed by pack id."""
    packs = {}
    for relpath in _LINTERS:
        name = "rulepack_" + relpath.replace("/", "_").replace("-", "_")[:-3]
        spec = importlib.util.spec_from_file_location(name, _ROOT / relpath)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        packs[module.RULEPACK["id"]] = module.RULEPACK
    return packs


def _print_version(as_json):
    """The kit version: every rulepack, its version, and its target."""
    packs = _rulepacks()
    if as_json:
        print(json.dumps({"rulepacks": packs}, ensure_ascii=False, sort_keys=True))
        return 0
    print("anti-slop-kit")
    for pid in sorted(packs):
        pack = packs[pid]
        print(f"  {pid} {pack['version']} calibrated {pack['calibrated']}")
    return 0


def main() -> int:
    argv = sys.argv[1:]
    if argv and argv[0] == "--version":
        return _print_version("--json" in argv[1:])
    if argv and argv[0] == "--rewrite":
        return rewrite_tool.main(argv[1:])
    if argv and argv[0] == "--transmit-check":
        return transmit_check.main(argv[1:])
    return lint_tool.main(argv)


if __name__ == "__main__":
    sys.exit(main())
