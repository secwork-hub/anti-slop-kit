# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
