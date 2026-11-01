# Usage Guide

Full guide to anti-slop-kit in your documentation workflow.

## Installation

### Method 1: Git Submodule (Recommended)

Add anti-slop-kit as a submodule to your project:

    git submodule add https://gitlab.com/ameobius-ai/anti-slop-kit.git .anti-slop

Install the pre-commit hook:

    ln -s ../../.anti-slop/hooks/pre-commit .git/hooks/pre-commit
    chmod +x .git/hooks/pre-commit

Pros:
- Version-controlled with your project
- Easy to update
- No global installation required

### Method 2: Manual Copy

Copy the skill directory to your project:

    cp -r /path/to/anti-slop-kit/en ./skills/

Note: The linter is standalone (stdlib only), so copying works without dependencies.

## Quick Start

### First Run

Lint a single file:

    python3 en/ste-lint.py path/to/document.md

Expected output:

    document.md   words= 250 total= 8 per100w= 3.20 maxsent= 18

### Understanding the Score

- words: Total word count
- total: Total violations found
- per100w: Violations per 100 words (lower is better)
- maxsent: Longest sentence length in words

Target scores:
- Clean documentation: < 2.0
- Acceptable: < 5.0
- Needs work: > 10.0

### Fixing Violations

Use --explain for detailed findings:

    python3 en/ste-lint.py --explain document.md

Output shows:
- Line number where the violation occurs
- Rule that was violated
- Match - the problematic text
- Suggestion - how to fix it

## Configuration

### Adjusting the Threshold

Set a maximum score threshold:

    ANTI_SLOP_MAX=5 git commit

### Language Detection

The pre-commit hook automatically detects language by file path:
- ru/* or *.ru.md -> Russian linter
- Everything else -> English linter

Override language detection:

    ANTI_SLOP_LANG=ru git commit

### English Contraction Matching

English phrase rules treat the straight apostrophe (`'`) and typographic apostrophe (`’`) as equivalent in contractions. For example, both `It's worth noting` and `It’s worth noting` are evaluated by the same phrase rule, while diagnostic positions still refer to the original source text.

### Excluding Regions

Exclude specific sections from linting:

    <!-- anti-slop: off -->
    This text will not be checked.
    <!-- anti-slop: on -->

### Overruling One Line

A region marker hides every finding in the block and records nothing about which
rule you overruled. For one false positive, name the rule instead:

    The file is read on startup. <!-- anti-slop: ignore passive_voice -->

The comment covers its own line only. `all` covers every rule on that line.
Names are case-insensitive and an unknown name matches nothing, so a typo leaves
the finding visible. The comment is removed before the line is scanned, so its
own words cannot become findings.

Suppression steers the findings, and with them the `--max-severity` veto. It
does not move the per-100-word rate, which measures volume over the whole text.
Record the reason in the commit message or the pull request description.

### The Severity Veto

`--max` is a rate. It cannot see one disqualifying finding in a long document,
because clean paragraphs dilute it. `--max-severity` reads the findings instead:

    python3 en/ste-lint.py --max 5 --max-severity minor docs/*.md

The tiers ascend `note < minor < major`, and the flag names the highest tier a
run tolerates, so `--max-severity minor` fails on a `major` finding and nothing
below it. `major` is reserved for `ai_slop` and the marketing categories in
every language: filler that marks the text as machine-written, and an adjective
that asserts a quality nobody measured. Both are information loss rather than
taste, which is the bar for a veto.

The two gates are independent. A CI job that wants both asks for both. The git
hook asks for both by default, at `--max 5 --max-severity minor`.

### Exempting a File

Some files have to carry slop to do their job. A catalogue of banned words that
must not contain the words it bans teaches nothing, a "before" sample that reads
well stops being a comparison, and a baseline that gets cleaned falsifies every
number calibrated against it. Those paths go in `.anti-slop-exempt` at the
repository root: one entry per line, two TAB-separated fields.

    GLOB<TAB>REASON

An exempt file is not linted at all. There is deliberately no half-exemption
that keeps the rate gate and drops only the veto. Measured across this
repository, the one file that fails the veto while passing the rate is a
catalogue, and every other catalogue fails both gates, so a second kind serves
one file here and serves it worse. One quoted phrase in an otherwise clean file
is overruled where it stands, with `<!-- anti-slop: ignore RULE -->`, which also
leaves the reason in the diff instead of in a list nobody reads.

Globs are shell patterns matched against the path from the repository root, so
`examples/*/before*.md` and `*/samples/baseline.md` both work. Blank lines and
lines starting with `#` are ignored. Set `ANTI_SLOP_EXEMPT_FILE` to read a list
from somewhere else, and `ANTI_SLOP_MAX_SEVERITY=` to an empty value to run the
rate gate alone.

The reason is a field rather than a comment because an exemption is a gate
switched off for a path, and the next reader deserves to know why without
opening a blame. `tests/test_exempt_list.py` enforces three things: an entry
with no reason fails, a glob that matches nothing fails, and an entry whose
files no longer trip the gate fails. The last one is the point. An
exemption that stops being load-bearing is an exemption to delete.

Your own prose does not belong in the list. Fix the word, or overrule the one
line where it stands and leave the reason in the diff.

### Cleaning Invisible Characters

Text pasted out of a chat window carries characters that do not render:
zero-width spaces, bidi overrides, tag characters, exotic spaces, noncharacters.
They break grep, diffs, word counts and search indexing. The sanitizer reports
them and repairs them:

    python3 tools/aslint/sanitize_tool.py draft.md          # report, exit 1 if repair is needed
    python3 tools/aslint/sanitize_tool.py --fix draft.md    # rewrite in place, atomically
    python3 -m tools.aslint.cli --sanitize --fix draft.md   # the same tool through aslint

Run it before the linter. Invisible characters are noise in every other
measurement.

Two rules keep it safe on real text. A joiner next to emoji, Indic, Arabic,
Hebrew, Thai, CJK or Hangul is load-bearing and is kept, while a joiner between
two Cyrillic words is stripped. Typography is left alone: guillemets are never
touched, and curly quotes and ellipses flatten only under
`--normalize-typography`, because the Russian rulepack requires «ёлочки» and
treats the em dash as correct punctuation. For the same reason `clean` is false
only when something needed repair. A reported em dash and a kept emoji joiner do
not fail a run.

## Workflows

### Workflow 1: Pre-Commit Hook (Recommended)

Best for: Active documentation projects

The hook runs automatically on every commit.

### Workflow 2: Manual Linting

Best for: Ad-hoc checks, CI pipelines

Lint multiple files:

    find docs -name "*.md" -exec python3 en/ste-lint.py {} +

### Workflow 3: CI Integration

Best for: Automated quality gates

GitHub Actions example:

    name: Documentation Quality
    on: [push, pull_request]
    jobs:
      lint:
        runs-on: ubuntu-latest
        steps:
          - uses: actions/checkout@v4
          - name: Set up Python
            uses: actions/setup-python@v5
            with:
              python-version: '3.11'
          - name: Check documentation quality
            run: python3 en/ste-lint.py --max 5 --format github docs/*.md

### Workflow 4: JSON Output for Tooling

Best for: Editor integration, dashboards

    python3 en/ste-lint.py --json document.md > report.json

## Advanced Usage

### Breakdown by Category

See slop vs structural violations separately:

    python3 en/ste-lint.py --breakdown document.md

### Filter by Category

Check only specific violation types:

    python3 en/ste-lint.py --only slop document.md
    python3 en/ste-lint.py --only cl document.md

### Advisory Prose Signals

The aslint JSON wrapper adds `prose_signals` to each result. Run it on standard input when a tool needs the structured result:

    printf '%s' 'Draft text.' | python3 tools/aslint/lint_tool.py --stdin

The object contains `burstiness`, `starter_repetition`, `staccato_punchlines`, and `advisories`. `burstiness` describes how uniform the sentence rhythm is; `starter_repetition` is the share of repeated two-word sentence starts; `staccato_punchlines` is true when consecutive short sentences repeat the same first word ("No prior. No nostalgia."). All values are `null` for fewer than five prose sentences. Headings, list items, blockquotes, inline code, fenced code, indented code blocks, and HTML comments do not count as prose sentences.

These signals are advisory only. They do not add findings, change `total` or score fields, or affect the command exit status. Treat an advisory as a prompt for human review, not as a blocking lint violation.

## Troubleshooting

### Problem: "Score too high" but text looks fine

Possible causes:
1. Nominalizations in technical context - Add to TECHNICAL_STEMS
2. Passive voice in procedural docs - Use anti-slop: off
3. Long sentences in explanations - Increase threshold

### Problem: False positives

Solutions:
1. Report as issue with the exact sentence
2. Exclude the region with anti-slop: off
3. Increase threshold for that file

### Problem: Pre-commit hook not running

Check:
- Hook exists and is executable: ls -la .git/hooks/pre-commit
- Hook is valid shell script: bash -n .git/hooks/pre-commit

## Performance

### Benchmarks

Tested on MacBook Pro M1, Python 3.11:

- Small docs (<1000 words): <100ms
- Medium docs (1000-5000 words): <500ms
- Large docs (>5000 words): <2s

### Optimization Tips

1. Lint in CI, not locally for very large documentation sets
2. Use --only flag to check specific violation types
3. Exclude generated content with anti-slop: off
4. Batch files instead of running linter per-file

## Next Steps

1. Install the pre-commit hook for automatic checking
2. Set a threshold that works for your team (start with 5.0)
3. Run on existing docs to establish baseline
4. Configure CI to prevent regressions
5. Report issues for false positives or missing rules

## Getting Help

- Issues: https://gitlab.com/ameobius-ai/anti-slop-kit/-/issues
- Contributing: See CONTRIBUTING.md
