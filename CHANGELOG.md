# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Invention veto in `validate_rewrite`. `gained_tokens` reports the numbers,
  underscore identifiers and URLs a rewrite introduced that the source never
  carried, and the verdict rejects on them. Until now the check ran in one
  direction only, so a rewrite that invented a figure still passed as long as
  its score fell. A re-formatted number is compared through its
  canonical forms, so one edit is not billed as both a loss and a fabrication.
- Severity tiers on every English and Russian finding: `note`, `minor`,
  `major`. `major` is reserved for the machine-signature filler (`ai_slop`) and
  the unsourced claim (`marketing_adjective`, `marketing`), which are
  information loss rather than taste.
- `--max-severity TIER`, a second gate that fails on any finding strictly above
  the tolerated tier whatever the rate says. `--max` measures volume over a
  text and cannot see one disqualifying finding in a long document. The two
  gates are independent and a CI job that wants both asks for both.
- Per-line suppression: `<!-- anti-slop: ignore RULE[, ...] -->` overrules the
  named rules on its own line, `all` overrules everything on it. The comment is
  removed before the scan, so it cannot create findings of its own. Region
  markers stay the tool for a quoted or generated block.
- `tools/aslint/sanitize_tool.py`, reachable as `aslint --sanitize`: repairs
  invisible and exotic characters in a draft instead of only failing a build
  over them. Joiners next to emoji, Indic, Arabic, Hebrew, Thai, CJK and Hangul
  are kept. A joiner between two Cyrillic words is stripped. Typography
  flattening is opt-in under `--normalize-typography`, because the Russian
  rulepack requires guillemets and treats the em dash as correct punctuation.
- `NOTICE`, naming the MIT project the sanitizer tables are ported from and
  what changed in the port.
- `.anti-slop-exempt`, the exemption list the hook reads: one entry per line as
  `GLOB<TAB>REASON`, and an exempt file is not linted at all. Two cases qualify
  - an exhibit whose slop is the point, and a catalogue that has to name banned
  wording to teach a rule. Every entry carries its reason in the file itself,
  and `tests/test_exempt_list.py` fails on an entry with no reason, on a glob
  that matches nothing, and on an entry whose files no longer trip the gate.

### Changed

- `validate_rewrite` results carry an `invention` key beside `fidelity`. The
  `fidelity` key keeps its name and shape.
- Linter findings carry a `severity` key. The wrapper in `tools/aslint/common.py`
  emits it only for languages that define a tier map, so a wrapper stays
  byte-identical to the linter it replaces.
- The English and Russian rulepacks report `calibrated: 2026-09-21`.
- `tools/hermes_registry.json` registers `sanitize` and describes the invention
  veto under `validate_rewrite`.
- `sanitize --fix` writes only the files it repaired. A sweep over a repository
  no longer rewrites the ones that were already clean, and `fixed` reports that
  a write happened instead of reporting that `--fix` was passed. An explicit
  `-o OUT` still always writes: that file is what the caller asked for.
- `tools/README.md` lists the sanitizer, `AGENTS.md` documents both gates, and
  `CONTRIBUTING.md` states the severity tier a new category needs.
- `hooks/pre-commit` runs the severity veto by default, tolerating `minor`. It
  was opt-in because the catalogues of banned words carry major findings by
  design; those paths now live in `.anti-slop-exempt`, which is the same fact
  recorded where the hook reads it. Setting `ANTI_SLOP_MAX_SEVERITY=` to an
  empty value still switches the veto off and leaves the rate gate running.
- The hardcoded skip patterns in the hook moved into `.anti-slop-exempt`, so one
  file is the single place a path is let through and every entry there says why.
- The hook falls back to the rate gate when a linter carries no severity map,
  instead of blocking the commit on a flag that linter does not know.
- Two `marketing_adjective` findings in the prose this branch added are fixed
  rather than exempted: the usage guide subtitle and one 0.1.0 entry both
  asserted a completeness nobody measured.
- `en/SKILL.md` and `ru/SKILL.md` tell a model not to exempt its own file, which
  is the cheap way to defeat a gate. `.pre-commit-config.example.yaml` now runs
  both gates so the example matches the hook, and says that the framework path
  calls the linters directly and never reads `.anti-slop-exempt`, so a path is
  exempted there with `exclude:` instead.
- `AGENTS.md` lists `.anti-slop-exempt` in the layout, next to the hooks it
  belongs to.

## [0.4.1] - 2026-10-15

### Fixed
- Language auto-detection routed any document containing Cyrillic to the
  Russian linter, so an English document quoting Russian terms was scored
  against the wrong rulepack (the kit's own README read 0.67/100w instead
  of 4.33). `ru` now requires a Cyrillic-majority letter share; embedded
  Cyrillic between 5% and 50% attaches a `lang_warning` naming `--lang ru`.

### Changed
- The README dropped its hallucinated sections (invented benchmark numbers,
  a 0-100 scoring scale that never existed, a dependency list naming PyYAML
  for a standard-library-only kit) and is now gated against a committed
  baseline (`.anti-slop-baseline.json`) in `scripts/check.sh`.

## [0.4.0] - 2026-10-15

### Added
- MCP stdio server (`aslint --mcp`): the four aslint tools over
  newline-delimited JSON-RPC 2.0 for any MCP client. Tool failure comes
  back as an `isError` result, not a protocol error; batches are
  answered as batches; protocol versions 2024-11-05/2025-03-26/2025-06-18
  are recognised.
- Baseline gating for the lint tool: `--baseline-write` records each
  file's score in `.anti-slop-baseline.json`, `--baseline` gates a file
  at its recorded score (the verdict turns negative only on
  regressions), `--baseline-prune` drops entries for deleted files,
  and untracked files gate at `--max` (default 2.0).
- Write-time gate (`aslint --pre-tool`): a PreToolUse hook that lints
  the prose an agent is about to write (Write/Edit/MultiEdit) and exits
  2 with findings on stderr above the limit (`--max` /
  `ANTI_SLOP_MAX`, default 2.0). Only prose suffixes are gated;
  malformed payloads fail open. The kit dogfoods it via
  `.claude/settings.json`.
- Per-rule off switch: every linter accepts `--off a,b`, and
  `.anti-slop.yaml` in the working directory (`rules: {id: off}`)
  disables noisy built-in rules for the linters, the wrappers, the
  baseline and the write-time gate at once. Values other than `off`
  are an error; unknown ids are ignored.
- `lint_file` resolves relative paths against the caller's working
  directory instead of the kit root, so wrappers and hooks work from
  any cwd.
- Repository history reconciled: the stalled local main (ahead 366,
  behind 400, two intertwined roots) was rebased onto the GitHub
  mainline; the GitLab mirror was fast-forwarded to the same tip.

## [0.3.0] - 2026-09-08

### Added
- Language auto-detection for es/de/fr: identify a document's language by its
  function words and warn when the match is too uncertain to trust, instead of
  requiring an explicit `--lang`.
- es/de/fr fidelity fixtures 16-18 in the eval suite (`evals/tasks/`), scored by
  `score.py` alongside the existing en/ru tasks.
- A lean `.gitlab-ci.yml` (single `gate` job) replacing GitLab Auto DevOps.

### Changed
- Linters load in-process instead of spawning one subprocess per file, and
  `lint_tool` pools file batches, cutting per-file overhead on multi-file runs.
- Security reporting points at the private GitHub Security Advisory as the
  single channel; dropped the dead `security@ameoblius.ai` address (full
  NXDOMAIN) and the unfilled `[INSERT SECURITY EMAIL]` placeholder.
- ruff config aligned with the declared py39 target: UP006/UP031/UP035/UP045/
  UP022 ignored surgically (UP045 is runtime-unsafe below py3.10), so
  `ruff check .` passes clean without dropping the pyupgrade rules that fit.
- Documented that detection FPR/FNR are English-only (the benchmark hardwires
  the en rulepack); es/de/fr detection metrics stay deferred pending a labeled
  multilingual corpus, while the kept-facts lane already covers them.

### Removed
- VS Code extension (`vscode-extension/`): removed as non-functional. It never
  worked against the linter CLI: wrong path (`..` resolves above the repo),
  unsupported `--json` flag, no `--stdin`, and a flat result shape the tool
  never emits (real output is `results[0].result` with line-based findings).
  Untested and outside the `scripts/check.sh` gate. The CLI linters remain the
  supported interface.

## [0.2.0] - 2026-09-07

### Added
- Multi-language linting beyond EN/RU: German (#236), French (#224, #225) and
  Spanish (#250, #252) linters, each with SKILL.md and clean/violation samples.
- VS Code extension with real-time linting (#237).
- Custom pattern rules via YAML (#232), plugin enable/disable lifecycle (#234)
  and Windows plugin installation (#235).
- Advisory prose signals: burstiness and repeated sentence heads; EN contraction
  gaps and staccato-punchline advisories.
- Technical-register allowlist for nominalization (EN, RU, ES) so precise domain
  nouns are not flagged as bureaucratese.
- RU: prefer an explicit agent over impersonal -ся constructions.
- Performance benchmarking infrastructure (#140) and cross-platform CI testing
  (Windows, macOS, Linux) (#129).
- Concurrency controls for all workflows; CODEOWNERS (#167) and commit-message
  validation in pre-commit hooks (#168).

### Changed
- ES linter reached feature parity with EN/RU: stats fields, --breakdown,
  --only, --explain and stdin (#271).
- Improved workflow efficiency with cancellation policies; enhanced
  infrastructure automation; dependencies updated via Dependabot.

### Fixed
- DE/FR: real stdin mode and strict unknown-flag handling (#269); report
  total_per100w, FR joins the LINTERS registry and --lang accepts de/fr (#265).
- CLI: exit 2 on a non-numeric --max across EN/RU/DE/FR (#244, #246); accept
  --format sarif (#243); match typographic apostrophes.
- Signal accuracy: exclude HTML comments and indented code from signals,
  wrap-stable sentence splitting, empty-input and code-fence guards, and floor
  the per-100-word rate denominator at 25 words.
- mypy: configuration and type annotations across evals/ and scripts/
  (#170–#198); `make typecheck` no longer aborts on the empty harness/ and
  hooks/ directories (mypy fails hard on a directory with no .py files).
- Restored the CI test matrix by terminating affected text files with a final
  newline.

## [0.1.0] - 2026-08-06

### Added
- Initial project structure
- Full CI/CD pipeline
- Pre-commit hooks for code quality
- Docker support for containerization
- Automated release workflow with PyPI publishing
- Dependabot for dependency updates
- GitHub Actions for all automation tasks
- Documentation (README, CONTRIBUTING, CODE_OF_CONDUCT, SECURITY)
