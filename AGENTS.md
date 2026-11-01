# AGENTS.md

Instructions for an agent that works in this repository.

## What this repository is

Controlled-language writing skills and deterministic linters that measure
the result. English follows ASD-STE100 mechanics; Russian follows GOST R
58049-2017, clause 8.2.3; Spanish, German and French carry their own rule sets.

The linter is the point. A skill claims an effect; only the linter shows one.

## Layout

```
en/SKILL.md, en/ste-lint.py, en/samples/     English skill, linter, samples
ru/SKILL.md, ru/ru-ste-lint.py, ru/samples/  Russian skill, linter, samples
es/, de/, fr/                                Spanish, German, French linters and samples
harness/SKILL.md                             separate skill: agent harness design
evals/                                       eval harness, first run 2026-08-04
examples/                                    before/after pairs, scores in notes
tests/                                       unittest suite, standard library only
tools/                                       JSON wrappers for agent harnesses
scripts/check.sh                             the whole gate in one entry point
hooks/pre-commit, hooks/pre-push             local git hooks
.anti-slop-exempt                            paths the hook skips, each with its reason
RESULTS.md                                   measured scores and their limits
```

## Commands

```sh
bash scripts/check.sh                            # the gate: tests, then linters
python3 -m unittest discover -s tests            # the test half alone
python3 en/ste-lint.py --max 2 en/samples/ste.md
python3 ru/ru-ste-lint.py --max 2 ru/samples/utr.md
python3 es/es-ste-lint.py --max 2 es/samples/skill.md
python3 de/de-ste-lint.py --max 2 de/samples/ste.md
python3 fr/fr-ste-lint.py --max 2 fr/samples/ste.md
python3 evals/score.py                          # score evals/tasks, JSON summary on stdout
python3 tools/aslint/sanitize_tool.py DRAFT.md   # report invisible characters
python3 tools/aslint/sanitize_tool.py DRAFT.md --fix
python3 en/ste-lint.py --max 5 --max-severity minor DRAFT.md
```

Exit codes for every linter: 0 passed, 1 failed a gate, 2 bad option or
unreadable file. `--max` gates the rate over the whole text; `--max-severity`
gates the worst single finding. The two are independent, because clean
paragraphs dilute a rate and hide one disqualifying line. `es`, `de` and `fr`
have no severity tiers yet and exit 2 on the flag.

## Rules

1. Standard library only. A skill directory is copied as a unit, and a copy with
   a dependency stops working somewhere else.
2. Do not merge the linters into a shared helper module. The duplication is
   deliberate: each file must run alone after it is copied.
3. A rule change needs a test in the same commit. A rule with no test is a guess.
4. Do not tune the sample texts to make a score look better. Change the rule or
   accept the number.
5. Do not change the output format of the linters. `evals/score.py`, the hook and
   the CI job read it.
6. Push code before the workflow that runs it. The reverse order left CI red for
   two commits.
7. Run `bash scripts/check.sh` before every push. GitHub Actions is disabled at
   the account level for this account, so `ci.yml` has never executed a single
   check run here. GitLab CI creates the `gate` job and then fails it with
   `ci_quota_exceeded` before it starts, so `.gitlab-ci.yml` has never run
   either. Nothing verifies a branch after it leaves the machine.
8. Never write a test count or a sample score into prose. Both drifted three
   times, and `tests/test_repo_integrity.py` now fails on either.

## Verification gate

Do not report a task as done until the test suite passes and the clean-sample
commands print the expected scores. State the numbers you saw. Do not claim a
command ran unless its output is in front of you.

A rate under `--max` is not a pass by itself. Run `--max-severity minor` on the
same text before calling it clean: the rate averages over the whole document, so
one machine-signature sentence in a long file stays under the limit. Overruling
a finding is done per line with `<!-- anti-slop: ignore RULE -->`, in the commit
that needs it, not by raising a limit.

## Out of scope

- No copy of the ASD-STE100 specification text. It is copyrighted. Mechanics
  only.
- No new language until an existing one has a real eval run behind it.
- No web service. The shipped surfaces are the five per-language linters, the
  package in `pyproject.toml`, the pre-commit plugin and the MCP server in
  `tools/aslint/mcp_server.py`. A new surface needs a decision, not a commit.

## When a part of this repository should be removed

| Part | Exists because | Remove when |
| --- | --- | --- |
| Word lists in the linters | Models repeat a small set of filler words | The lists stop matching new model output |
| The skills | Models do not hold a register without instruction | A model holds the register with a one-line prompt |
| `evals/` | Nobody has measured the skills on tasks | The measurement is done and repeated |
