# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
- Comprehensive CI/CD pipeline
- Pre-commit hooks for code quality
- Docker support for containerization
- Automated release workflow with PyPI publishing
- Dependabot for dependency updates
- GitHub Actions for all automation tasks
- Documentation (README, CONTRIBUTING, CODE_OF_CONDUCT, SECURITY)
