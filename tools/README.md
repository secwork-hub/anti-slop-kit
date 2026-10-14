# tools/

JSON wrappers around the five linters, built for agent harnesses.

The linters in `en/`, `ru/`, `es/`, `de/` and `fr/` are the engine.
These wrappers expose that engine as tools an agent can call: one
JSON object in, one JSON object out, no prose on stdout.

Rule 1 of AGENTS.md applies here too: standard library only. A wrapper
with a dependency stops working the day the harness changes.

## The four tools

| Tool | Entry point | What it does |
|------|-------------|--------------|
| `lint_file` | `tools/aslint/lint_tool.py FILE [FILE ...]` | Lint files, one result per file. |
| `lint_text` | `tools/aslint/lint_tool.py --stdin` | Lint text from stdin. |
| `validate_rewrite` | `tools/aslint/rewrite_tool.py ORIGINAL.md REWRITE.md` | Accept or reject a rewrite. |
| `transmit_check` | `tools/aslint/transmit_check.py SOURCE.md TRANSMITTED.md` | Check what survived one hop. |

Language is auto-detected per input: Cyrillic routes to the Russian
linter, everything else to the English one. `--lang en`, `--lang ru`,
`--lang es`, `--lang de` or `--lang fr` overrides detection. The
three newer languages are opt-in by flag: auto-detection only tells
Cyrillic apart, and a wrong guess is worse than an explicit flag.

## Contract

- stdout carries exactly one JSON object per run. Diagnostics go to
  stderr. A parser never meets prose.
- Exit codes: 0 ran and passed, 1 ran and failed its check, 2 bad
  arguments or unreadable input.
- Deterministic. The same input twice gives the same output. No
  network, no clock, no randomness.
- `validate_rewrite` does not generate rewrites. Generation belongs to
  the model; the tool only measures what the model produced. Per
  PURPOSE.md the LLM stays outside the tool.

`tools/hermes_registry.json` lists the four tools and this contract in
machine readers. The tests in `tests/test_hermes_tools.py` keep the
registry honest.

## baseline

Legacy prose should not block the gate forever. `--baseline-write`
records each file's current score in `.anti-slop-baseline.json` (in the
current directory, keyed by paths relative to it). From then on
`--baseline` gates a file at its recorded score instead of a global
limit: the verdict turns negative only when the text scores worse than
it did at write time. Files with no baseline entry gate at `--max`
(default 2.0, matching the CI sample convention). `--baseline-prune`
drops entries whose files no longer exist.

```sh
python3 tools/aslint/lint_tool.py --baseline-write docs/*.md
python3 tools/aslint/lint_tool.py --baseline docs/*.md   # exit 1 on regressions
python3 tools/aslint/lint_tool.py --baseline-prune
```

Each result carries a `baseline` block: `status` (`pass`, `fail`,
`untracked-pass`, `untracked-fail`), the `limit` and the current
`score`.

## .anti-slop.yaml

A `rules:` mapping in `.anti-slop.yaml` (current directory) disables
noisy built-in rules everywhere at once: the linters' `--off` flag, the
wrappers, the baseline and the write-time gate all read the same set.

```yaml
rules:
  semicolon: off
  passive_voice: off
```

Values other than `off` are an error, not a warning: a typo must not
silently keep a rule on. Unknown rule ids are ignored — they may belong
to a newer linter than the one running. The linters also take the set
directly: `--off semicolon,contraction`.

## validate_rewrite

A rewrite passes when both hold:

1. the score does not rise: rewrite total per 100 words is at most the
   original's;
2. nothing lossy disappeared: every number, every underscore
   identifier, and every URL in the original still appears in the
   rewrite.

The second condition is the fidelity half. A rewrite that reads better
but drops `restart_window_ms` has changed the meaning, and the tool
rejects it with the missing tokens named in the output.

## transmit_check

The fidelity primitive for a hop in the channel: a source text goes
in, whatever arrived at the next hop goes in, and the tool reports
which bits survived.

Checks:

- `numbers`: counts, offsets, versions from the source;
- `identifiers`: tokens with an underscore (config keys, names);
- `urls`: every link, stripped of trailing punctuation;
- `constraints`: exact strings the caller names with `--require`;
- `ordering`: `--order` tokens keep their relative order.

A hop that loses a number fails the check, and the output names the
missing tokens. This is the building block for measuring drift across
human and robot hops.

## Examples

```sh
python3 tools/aslint/lint_tool.py en/samples/ste.md
python3 tools/aslint/lint_tool.py --stdin < draft.md
python3 tools/aslint/rewrite_tool.py original.md rewrite.md
python3 tools/aslint/transmit_check.py source.md transmitted.md \
    --require "port 8443" --order alpha gamma
```

## MCP server

`aslint --mcp` (or `python3 tools/aslint/mcp_server.py`) serves the same
four tools over the MCP stdio transport: newline-delimited JSON-RPC 2.0,
stdout carries only protocol messages. Any MCP client can call
`slop_lint_text`, `slop_lint_file`, `slop_validate_rewrite` and
`slop_transmit_check`; tool results are the same JSON dicts the CLIs
print. A failing tool (unreadable file, linter error) comes back as an
`isError` result, not a protocol error.

Client config entry (Claude Code, Cursor, any stdio client):

```json
{
  "mcpServers": {
    "anti-slop-kit": {
      "command": "aslint",
      "args": ["--mcp"]
    }
  }
}
```

Protocol versions `2024-11-05`, `2025-03-26` and `2025-06-18` are
recognised; an unknown requested version negotiates down to the newest
supported one. Batch requests are answered as a batch; notifications get
no reply. Tests: `tests/test_mcp_server.py`.

## Write-time gate

`aslint --pre-tool` (or `python3 tools/aslint/pre_tool.py`) is the
pre-commit hook moved to the moment of the edit: it reads a PreToolUse
JSON payload from stdin, lints the prose the agent is about to write
(Write content, Edit new_string, MultiEdit edits), and exits 2 with
the findings on stderr when the text scores above the limit — a Claude
Code hook cancels the write and hands the findings back to the model.
Clean text exits 0 with no output.

Only prose files are gated (`.md`, `.mdx`, `.rst`, `.txt`, `.adoc`);
code edits pass untouched. The limit is `--max N` or `ANTI_SLOP_MAX`
(default 2.0). A malformed payload fails open: the hook never breaks an
agent flow over a format drift.

Hook entry for `.claude/settings.json`:

```json
{
  "hooks": [
    {
      "matcher": "Write|Edit|MultiEdit",
      "hooks": [
        {
          "type": "command",
          "command": "python3 <path to repo>/tools/aslint/pre_tool.py"
        }
      ]
    }
  ]
}
```

Tests: `tests/test_pre_tool.py`.
