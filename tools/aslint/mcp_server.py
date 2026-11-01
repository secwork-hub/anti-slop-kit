"""MCP server: the four aslint tools over stdio JSON-RPC 2.0.

Usage:
    python3 tools/aslint/mcp_server.py     # stdio loop until EOF
    aslint --mcp                           # same, via the CLI router

Transport: newline-delimited JSON-RPC 2.0 (the MCP stdio transport).
stdout carries only protocol messages, one JSON object per line;
diagnostics go to stderr. Requests without an "id" are notifications
and get no reply. A batch (a JSON array in) is answered with a batch.

Methods: initialize, ping, tools/list, tools/call. Tool failure (an
unreadable file, a linter crash) comes back as an isError tool result,
not a protocol error; protocol errors keep the JSON-RPC codes.

Stdlib only, like the rest of the kit.
"""

from __future__ import annotations

import json
import pathlib
import sys
from typing import Any

# The kit's own modules must win over any OTHER copy of the kit on sys.path. A stale
# `anti-slop-kit` in site-packages resolved `tools.aslint` to itself, so KIT_ROOT pointed at
# site-packages and every linter call died on a missing `site-packages/en/ste-lint.py`
# (measured 2026-11-02: tests/test_mcp_server.py was red for that reason, not for its own).
_KIT_ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(_KIT_ROOT) not in sys.path:
    sys.path.insert(0, str(_KIT_ROOT))

try:  # package import (tests, pip install) or direct script run
    from tools.aslint.lint_tool import lint_file, lint_text_tool
    from tools.aslint.rewrite_tool import validate_rewrite
    from tools.aslint.transmit_check import transmit_check
except ImportError:
    from lint_tool import lint_file, lint_text_tool  # type: ignore[no-redef]
    from rewrite_tool import validate_rewrite  # type: ignore[no-redef]
    from transmit_check import transmit_check  # type: ignore[no-redef]

SERVER_NAME = "anti-slop-kit"
try:
    from importlib.metadata import version as _pkg_version

    SERVER_VERSION = _pkg_version("anti-slop-kit")
except Exception:  # not installed as a package: repo checkout
    SERVER_VERSION = "0.1.0"

SUPPORTED_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
LANGS = ("en", "ru", "es", "de", "fr")

PARSE_ERROR = -32700
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602

_LANG_SCHEMA = {"type": "string", "enum": list(LANGS),
                "description": "Linter to run. Omit for auto-detect "
                               "(Cyrillic routes to ru, the rest to en)."}

TOOLS = [
    {
        "name": "slop_lint_text",
        "description": "Lint a text string for AI slop and controlled-"
                       "language violations. Returns the lint result as "
                       "JSON: scores per 100 words and the findings.",
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string"},
                           "lang": _LANG_SCHEMA},
            "required": ["text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "slop_lint_file",
        "description": "Lint one file. Relative paths resolve against "
                       "the server's working directory.",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string"},
                           "lang": _LANG_SCHEMA},
            "required": ["path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "slop_validate_rewrite",
        "description": "Accept or reject a rewrite: the score must not "
                       "rise and no number, identifier or URL may be "
                       "lost. Returns verdict accept|reject with reasons.",
        "inputSchema": {
            "type": "object",
            "properties": {"original": {"type": "string"},
                           "rewrite": {"type": "string"},
                           "lang": _LANG_SCHEMA},
            "required": ["original", "rewrite"],
            "additionalProperties": False,
        },
    },
    {
        "name": "slop_transmit_check",
        "description": "Check what survived one hop from source to "
                       "transmitted: numbers, identifiers, URLs, named "
                       "constraints and token ordering.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "transmitted": {"type": "string"},
                "require": {"type": "array", "items": {"type": "string"},
                            "description": "Exact strings that must survive."},
                "order": {"type": "array", "items": {"type": "string"},
                          "description": "Tokens that must keep this order."},
            },
            "required": ["source", "transmitted"],
            "additionalProperties": False,
        },
    },
]

_TOOLS_BY_NAME = {t["name"]: t for t in TOOLS}


class InvalidParams(Exception):
    """A tools/call argument failed validation. Maps to -32602."""


class _MethodNotFound(Exception):
    pass


def _check_lang(value: Any) -> str | None:
    if value is None:
        return None
    if value not in LANGS:
        raise InvalidParams("lang must be one of %s" % ", ".join(LANGS))
    return value


def _need_str(args: dict[str, Any], key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str):
        raise InvalidParams("argument %r must be a string" % key)
    return value


def _need_str_list(args: dict[str, Any], key: str) -> list[str]:
    value = args.get(key)
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise InvalidParams("argument %r must be a list of strings" % key)
    return value


def _call_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name not in _TOOLS_BY_NAME:
        raise InvalidParams("unknown tool %r" % name)
    if name == "slop_lint_text":
        return lint_text_tool(_need_str(args, "text"),
                              _check_lang(args.get("lang")))
    if name == "slop_lint_file":
        return lint_file(_need_str(args, "path"),
                         _check_lang(args.get("lang")))
    if name == "slop_validate_rewrite":
        return validate_rewrite(_need_str(args, "original"),
                                _need_str(args, "rewrite"),
                                _check_lang(args.get("lang")))
    return transmit_check(_need_str(args, "source"),
                          _need_str(args, "transmitted"),
                          constraints=_need_str_list(args, "require"),
                          ordered=_need_str_list(args, "order"))


def _initialize(params: dict[str, Any] | None) -> dict[str, Any]:
    requested = (params or {}).get("protocolVersion")
    chosen = (requested if requested in SUPPORTED_PROTOCOLS
              else SUPPORTED_PROTOCOLS[0])
    return {
        "protocolVersion": chosen,
        "capabilities": {"tools": {}},
        "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
    }


def _dispatch(method: Any, params: dict[str, Any] | None) -> dict[str, Any]:
    """Run one method. Returns the result object."""
    if method == "initialize":
        return _initialize(params)
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        if not isinstance(params, dict) or not isinstance(params.get("name"), str):
            raise InvalidParams("tools/call needs params.name")
        try:
            result = _call_tool(params["name"], params.get("arguments") or {})
        except InvalidParams:
            raise
        except Exception as exc:  # tool failed: report as isError result
            return {"content": [{"type": "text", "text": str(exc)}],
                    "isError": True}
        return {"content": [{"type": "text",
                             "text": json.dumps(result, ensure_ascii=False)}],
                "isError": False}
    raise _MethodNotFound(method)


def handle(msg: Any) -> dict[str, Any] | None:
    """Handle one decoded JSON-RPC message. Returns a response dict,
    or None for notifications (messages without an id)."""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
        return {"jsonrpc": "2.0", "id": None,
                "error": {"code": -32600, "message": "invalid request"}}
    mid = msg.get("id")
    method = msg.get("method")
    try:
        result = _dispatch(method, msg.get("params"))
    except _MethodNotFound:
        if mid is None:
            return None
        return {"jsonrpc": "2.0", "id": mid,
                "error": {"code": METHOD_NOT_FOUND,
                          "message": "method not found: %s" % method}}
    except InvalidParams as exc:
        if mid is None:
            return None
        return {"jsonrpc": "2.0", "id": mid,
                "error": {"code": INVALID_PARAMS, "message": str(exc)}}
    if mid is None or (isinstance(method, str)
                       and method.startswith("notifications/")):
        return None
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def _write(obj: Any) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def serve(stream: Any = None, out: Any = None) -> int:
    """The stdio loop. Reads newline-delimited JSON until EOF."""
    stream = stream if stream is not None else sys.stdin
    out = out if out is not None else _write
    for line in stream:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            out({"jsonrpc": "2.0", "id": None,
                 "error": {"code": PARSE_ERROR, "message": "parse error"}})
            continue
        if isinstance(msg, list):
            replies = [r for r in (handle(m) for m in msg) if r is not None]
            if replies:
                out(replies)
            continue
        reply = handle(msg)
        if reply is not None:
            out(reply)
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv:
        print("mcp_server takes no arguments; it serves stdio until EOF",
              file=sys.stderr)
        return 2
    return serve()


if __name__ == "__main__":
    sys.exit(main())
