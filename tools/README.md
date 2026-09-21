# tools/

JSON wrappers around the five linters, built for agent harnesses.

The linters in `en/`, `ru/`, `es/`, `de/` and `fr/` are the engine.
These wrappers expose that engine as tools an agent can call: one
JSON object in, one JSON object out, no prose on stdout.

Rule 1 of AGENTS.md applies here too: standard library only. A wrapper
with a dependency stops working the day the harness changes.

## The tools

| Tool | Entry point | What it does |
|------|-------------|--------------|
| `lint_file` | `tools/aslint/lint_tool.py FILE [FILE ...]` | Lint files, one result per file. |
| `lint_text` | `tools/aslint/lint_tool.py --stdin` | Lint text from stdin. |
| `validate_rewrite` | `tools/aslint/rewrite_tool.py ORIGINAL.md REWRITE.md` | Accept or reject a rewrite. |
| `transmit_check` | `tools/aslint/transmit_check.py SOURCE.md TRANSMITTED.md` | Check what survived one hop. |
| `sanitize` | `tools/aslint/sanitize_tool.py FILE [FILE ...]` | Repair invisible and exotic characters. |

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

`tools/hermes_registry.json` lists every tool and this contract in
machine readers. The tests in `tests/test_hermes_tools.py` keep the
registry honest.

## validate_rewrite

A rewrite passes when all three hold:

1. the score does not rise: rewrite total per 100 words is at most the
   original's;
2. nothing lossy disappeared: every number, every underscore
   identifier, and every URL in the original still appears in the
   rewrite;
3. nothing appeared: the rewrite introduces no number, no underscore
   identifier and no URL that the original did not carry.

Conditions 2 and 3 are the two halves of fidelity. A rewrite that reads
better but drops `restart_window_ms` has changed the meaning, and a
rewrite that supplies a figure the source never stated has invented one.
The tool rejects either and names the tokens in its output, under
`fidelity` for the lost half and `invention` for the added half.

A re-formatted number is not an invention. `1,000` written as `1000` is
compared through its canonical forms, so one edit is not billed twice,
once as a loss and once as a fabrication. The bias is deliberate: a veto
that fires on formatting is a veto a team switches off.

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

## sanitize

`scripts/check_control_chars.py` is a gate over the sources of this
repository: it fails a build and repairs nothing. `sanitize` is the same
knowledge pointed at a draft someone pasted out of a chat window.

- deletes zero-width spaces, bidi overrides, tag characters and
  noncharacters;
- strips a joiner between two Cyrillic words, keeps a joiner that
  carries meaning (emoji, Indic, Arabic, Hebrew, Thai, CJK, Hangul);
- replaces exotic spaces with the plain one;
- leaves typography alone unless `--normalize-typography` asks for it.

`--fix` rewrites the file in place, atomically: a temporary file plus
`os.replace`, so an interrupted run leaves the original intact. `-o OUT`
writes elsewhere, `--stdin` reads the draft from standard input.

`clean` in the result means "nothing here needed repair", not "nothing
was noticed". A reported em dash and a kept emoji joiner do not fail a
run. Under the opposite reading our own Russian samples fail, because
the rulepack requires guillemets and treats the em dash as correct.

## Examples

```sh
python3 tools/aslint/lint_tool.py en/samples/ste.md
python3 tools/aslint/lint_tool.py --stdin < draft.md
python3 tools/aslint/rewrite_tool.py original.md rewrite.md
python3 tools/aslint/transmit_check.py source.md transmitted.md \
    --require "port 8443" --order alpha gamma
python3 tools/aslint/sanitize_tool.py pasted.md          # report only
python3 tools/aslint/sanitize_tool.py pasted.md --fix    # repair in place
```
