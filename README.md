![anti-slop-kit — Write clearly. Check the result.](assets/brand/readme-cover.svg)

# anti-slop-kit

**A skill tells the model how to write. A linter checks what it wrote.**

Controlled-language writing skills and deterministic linters for technical prose.
English follows ASD-STE100 mechanics. Russian follows GOST R 58049-2017,
clause 8.2.3. Spanish, German and French have their own rule sets.

[Quick start](#quick-start) · [CLI usage](#usage) · [Agent tools and MCP](tools/README.md) · [Before/after examples](examples/)

[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

Use it for technical documentation, not as a general measure of writing quality.
See [scope and limits](#who-this-is-for).

**Checks:** run [`bash scripts/check.sh`](#the-gate) before pushing.
The local gate is the entry point. A badge is not proof that checks ran.

## Installation

### Prerequisites

- Python 3.9 or higher
- pip (Python package manager)

### Quick Install

Install via pip:

    pip install anti-slop-kit

### Development Install

Clone and install in development mode:

    git clone https://gitlab.com/ameobius-ai/anti-slop-kit.git
    cd anti-slop-kit
    pip install -e ".[dev]"
    pip install pre-commit
    pre-commit install

### Verify Installation

Check if package is installed:

    anti-slop-check --version

The command lists every rulepack with its version and calibration date.
The language linters themselves ship in the source tree, so a
non-editable `pip install` carries only the `tools` package - install
editable (`pip install -e .`) to lint with the rulepacks.

Or run tests:

    python -m pytest tests/


## Usage

The linters are the interface: `python3 en/ste-lint.py FILE` (likewise
`ru/`, `es/`, `de/`, `fr/`). Agent-facing wrappers — JSON in, JSON out,
plus an MCP server, baseline gating and a write-time hook — live in
`tools/aslint/`; see [tools/README.md](tools/README.md). `.anti-slop.yaml`
in a project root disables rules that are wrong for a document class.
Walkthroughs with real before/after pairs: [docs/USAGE.md](docs/USAGE.md)
and [examples/](examples/).

## Who this is for

**Use this for:** API docs, runbooks, release notes, incident reports, onboarding
docs, support macros, changelogs — any text where a reader must act correctly on
the first read. Also useful as a gate on LLM-generated documentation.

**Do not use this for:** essays, marketing copy where voice is the point, fiction,
or anything where rhythm and register matter more than being parsed correctly.
The sentence-length and semicolon rules will fight you, and they should: they come
from maintenance-manual standards, not from general writing advice.

**What the score means:** violations per 100 words. A smoke alarm, not a grade.
The useful signal is the delta across revisions of the same text. An absolute
threshold means something only once a team picks one for a document class — the
CI samples gate at 2, and that is a convention, not a law.

## What is in here

```
AGENTS.md                instructions for an agent working in this repository
en/SKILL.md              ste-writing skill, English
en/ste-lint.py           English linter, 11 rule groups
en/samples/              one slop text and one clean rewrite
ru/SKILL.md              utrya-writing skill, Russian
ru/ru-ste-lint.py        Russian linter, 13 rule groups + typography
ru/samples/              one slop text and one clean rewrite
es/, de/, fr/            Spanish, German, French linters and samples
harness/SKILL.md         separate skill: how to design an agent harness
evals/                   eval harness: 14 tasks, 4 conditions, scorer, runner
examples/                five before/after pairs with measured scores
tests/                   unittest suite, standard library only
tools/                   aslint: linter wrappers, rewrite/transmit/
                         sanitize tools, MCP server, write-time gate
scripts/check.sh         the whole gate: tests, then the sample linters
hooks/pre-commit         git hook: the rate gate and the veto on staged markdown
hooks/pre-push           git hook that runs the whole gate before a push
.anti-slop-exempt        paths the hook lets through, each with its reason
.pre-commit-config.example.yaml
RESULTS.md               measured scores and their limits
NOTICE                   third-party attribution for the ported sanitizer tables
CONTRIBUTING.md          how to contribute rules, tests, and fixes
demo.sh                  one-command demo: samples, findings, tests
```

## Quick start

```sh
git clone https://gitlab.com/ameobius-ai/anti-slop-kit
cd anti-slop-kit

./demo.sh
```

Or step by step:

```sh
python3 en/ste-lint.py en/samples/baseline.md en/samples/ste.md
python3 ru/ru-ste-lint.py ru/samples/baseline.md ru/samples/utr.md

python3 -m unittest discover -s tests
```

No dependencies. Python 3.9 or later. The linters use the standard library only,
because a skill directory is copied as a unit and must keep working after the copy.

## The gate

One entry point runs everything this project checks:

```sh
bash scripts/check.sh          # tests, then the sample linters
bash scripts/check.sh tests
bash scripts/check.sh lint
```

`.github/workflows/ci.yml` calls the same script, so a green local run and a
green CI run cannot disagree about what they checked.

GitHub Actions is disabled at the account level for the account that hosts this
repository: `POST /actions/workflows/ci.yml/dispatches` answers 422, `Actions
has been disabled for this user`. Until that is lifted the workflow never runs
here, and the local hooks are the only enforcement that exists:

```sh
ln -s ../../hooks/pre-commit .git/hooks/pre-commit   # blocks one bad file
ln -s ../../hooks/pre-push   .git/hooks/pre-push     # blocks a bad push
```

The workflow file stays in the tree because a fork with Actions enabled runs it
unchanged.

## Score

The score is violations per 100 words. Lower is cleaner.

| Text | Score | Longest sentence |
| --- | --- | --- |
| `en/samples/baseline.md` | 29.94 | 49 words |
| `en/samples/ste.md` | 0.83 | 14 words |
| `ru/samples/baseline.md` | 34.19 | 27 words |
| `ru/samples/utr.md` | 0.00 | 11 words |

Read `RESULTS.md` before you quote these numbers. Two texts per language is a
smoke test, not a benchmark. `evals/` holds the harness for a real measurement
across seven tasks per language and four prompt conditions. First live runs were
executed on 2026-08-04 (EN 23/28 cells, RU 24/28, via a local OpenAI-compatible
gateway); see `evals/README.md` for the setup and scores. No number on this page
comes from it yet. A separate lane scores the detection side:
`evals/detection_benchmark.py` runs every kit signal over a labeled AI/human
corpus (public eras via the fetchers in `scripts/`, the current generation via
`scripts/corpus_from_evals_run.py` on top of a `run.py` run); the measured
tables are in `RESULTS.md`, under the era ladder.

## Russian is a first-class citizen

The RU side is not a translation of the EN side. English plain-language tooling
is crowded; a deterministic Russian linter is rare. It targets канцелярит,
отглагольные существительные, цепочки родительного падежа and причастные
обороты, plus typography (ёлочки, тире), against ГОСТ Р 58049-2017 §8.2.3 (УТР).
It carries its own lexicon, its own morphology handling (ё-folding, a participle
stoplist), and its own samples and scores.

## Use it in a pipeline

The linters return exit code 1 when a file scores above the limit, so they can
gate a build:

```sh
python3 en/ste-lint.py --max 5 docs/*.md
python3 ru/ru-ste-lint.py --max 5 --json README.ru.md
```

Exit codes:

- `0`: every file is at or below the limit, or no limit was given
- `1`: at least one file is above the limit
- `2`: bad option or unreadable file

### Two gates, two questions

`--max` is a rate over the whole text. It cannot see one disqualifying finding
in a long document: clean paragraphs carry one unsourced claim past any
threshold. `--max-severity` is the veto that does, and it reads the findings
rather than the rate.

```sh
python3 en/ste-lint.py --max 5 --max-severity minor docs/*.md
```

`--max-severity TIER` fails on any finding strictly above `TIER`, where the
tiers ascend `note < minor < major`. `major` is reserved for two categories in
every language: the machine-signature filler (`ai_slop`) and the unsourced
claim (`marketing_adjective` / `marketing`). Both are information loss rather
than taste, which is the bar for a veto. Register and rhythm rules stay `minor`
or `note` and belong to the rate.

The two gates are independent: a file can pass one and fail the other, and a
CI job that wants both asks for both.

Git hook:

```sh
ln -s ../../hooks/pre-commit .git/hooks/pre-commit
chmod +x hooks/pre-commit
ANTI_SLOP_MAX=3 git commit              # change the rate limit for one commit
ANTI_SLOP_MAX_SEVERITY=note git commit  # tolerate only notes
ANTI_SLOP_MAX_SEVERITY= git commit      # the rate gate alone, veto off
git commit --no-verify                  # skip the hook
```

Both gates run by default. Some files have to carry slop to do their job, and
those paths are listed in `.anti-slop-exempt` at the repository root: one entry
per line, `GLOB<TAB>REASON`. An exempt file is not linted at all, so the list is
for two things only. An exhibit, whose slop is the point: a "before" sample, a
calibration baseline. And a catalogue, which has to name banned wording to teach
a rule.

The reason is a field and not a comment, because an exemption is a gate switched
off for a path and the next reader deserves to know why. `tests/test_exempt_list.py`
enforces that, plus two more: a glob matching nothing fails, and an entry whose
files no longer trip the gate fails. The last one is the point. An exemption that
stops being load-bearing is an exemption to delete.

Your own prose does not belong in the list. Fix the word, or overrule the single
line where it stands.

For [pre-commit](https://pre-commit.com), copy `.pre-commit-config.example.yaml`
and adjust the two paths.

## Explain a score

A score says where the problems are, not only how many. `--explain` prints one
line per finding: line number, rule, matched text, and the suggested fix.

```sh
python3 en/ste-lint.py --explain docs/draft.md
```

```text
draft.md                     words=  412 total=   9 per100w=  2.18 maxsent= 24
  L14    passive_voice         'is handled'                           Name the actor. Use active voice.
  L22    banned_word           'utilize'                              Use 'use' instead.
```

## Split the score

One total hides two different problems. `--breakdown` prints them apart: `slop`
counts banned words, marketing adjectives, AI filler and hedges; `cl` counts the
controlled-language mechanics, which are sentence length, passive voice,
nominalizations and participle chains.

```sh
python3 ru/ru-ste-lint.py --breakdown ru/samples/baseline.md
python3 en/ste-lint.py --only slop docs/draft.md
```

```text
baseline.md            words=  117 total=   40 per100w= 34.19 maxsent= 27 slop=   16 cl=   24
```

The split changes what you do next. In `ru/samples/baseline.md`, 24 of the 39
findings are structural, so a search for banned words finds 16 and misses the
larger half. `--only slop` and `--only cl` gate on one component alone, which
helps when a document class tolerates long sentences but not marketing language.

## GitHub Actions annotations

`--format github` emits workflow commands, so findings appear inline on pull
request diffs when the linter runs in GitHub Actions:

```yaml
- name: Lint prose
  run: python3 en/ste-lint.py --format github --max 5 docs/*.md
```

Each finding becomes a `::warning` annotation with file, line, rule name and
suggested fix. Combine with `--max` to fail the job and annotate at once.

## Exclude a region

The linters skip frontmatter, code blocks, inline code, link targets, bare URLs
and HTML comments. To exclude prose as well:

```markdown
<!-- anti-slop: off -->
A quoted paragraph that you must not rewrite.
<!-- anti-slop: on -->
```

## Overrule one line

A region marker is the wrong tool for a single false positive: it hides every
other finding in the block and records nothing about which rule you overruled.
An inline comment names the rules and covers only its own line:

```markdown
The parser utilizes the cache. <!-- anti-slop: ignore banned_word -->
```

`all` overrules every rule on the line. Names are case-insensitive, an unknown
name matches nothing, and the comment is removed before the scan so it cannot
create findings of its own. Say why you overruled a rule in the commit message
or the pull request description. An unexplained suppression is a rule you
silently switched off.

Suppression steers the findings, and with them the `--max-severity` veto. It
does not move the per-100-word rate, which is a volume measure over the whole
text.

## Clean a pasted draft

Text copied out of a chat window carries characters that do not render:
zero-width spaces, bidi overrides, tag characters, exotic spaces,
noncharacters. They break grep, diffs, word counts and search indexing. The
sanitizer reports them and, with `--fix`, removes them:

```sh
python3 tools/aslint/sanitize_tool.py draft.md            # report only, exit 1 if it needs repair
python3 tools/aslint/sanitize_tool.py --fix draft.md      # rewrite in place, atomically
python3 -m tools.aslint.cli --sanitize --fix draft.md     # the same tool through the umbrella CLI
```

Run it before the linter, because invisible characters are noise in every other
measurement.

Two rules make it safe on real text:

- A joiner next to emoji, Indic, Arabic, Hebrew, Thai, CJK or Hangul is
  load-bearing and is kept. A joiner between two Cyrillic words is not, and is
  stripped.
- Typography is left alone. Guillemets are never touched, and curly quotes and
  ellipses flatten only under `--normalize-typography`. The Russian rulepack
  requires «ёлочки» and treats the em dash as correct punctuation, so a cleaner
  that flattens them by default fights the rules of this kit.

The verdict follows the same logic: `clean` is false only when something needed
repair. A reported em dash and a kept emoji joiner do not fail a run.

## What the score does not tell you

The linters match patterns. They do not read.

- A score of 0 says nothing about whether the text is correct or complete.
- Every rule can produce a false positive. Passive voice is right when the actor
  is unknown. Some long sentences are clear.
- Use the score to find candidates for a rewrite, not to grade a writer.

## Examples

The [examples directory](examples/) holds runnable before/after pairs with
measured scores: `basic-lint`, `custom-rules`, `rewrite-validation`,
`transmit-check`, and per-language API doc, incident report and release
note cases (`en-*`, `ru-*`). [USAGE.md](docs/USAGE.md) walks them.

## Security

Report vulnerabilities through a private
[confidential issue](https://gitlab.com/ameobius-ai/anti-slop-kit/-/issues/new?issue[confidential]=true),
not a public issue. Details: [SECURITY.md](SECURITY.md).

The linters read only the files you name, send nothing anywhere, and
execute nothing they analyze. Runtime dependencies: none.

## FAQ

**Q: What does the score mean?**
A: Violations per 100 words. Lower is cleaner. It is a smoke alarm, not a
grade — see "What the score means" above.

**Q: What languages are supported?**
A: English, Russian, Spanish, German and French — each linter lives in its
`<lang>/` directory, and every clean sample is pinned in the gate.

**Q: A rule is wrong for my document class. How do I turn it off?**
A: `.anti-slop.yaml` in the project root: `rules: {rule_id: off}`.
For one run: `--off rule_id`. See [tools/README.md](tools/README.md).

**Q: Does it send data anywhere?**
A: No. The linters are standard-library Python over local files.

**Q: How fast is it?**
A: Milliseconds per document — regex over text, no dependencies.
`scripts/benchmark.py` measures the eval harness.

## Contributing

See `CONTRIBUTING.md` for the ground rules (standard library only, no shared
modules between linters, a test in the same commit as a rule change) and how to
add a banned word or report a false positive.

## Sources

- ASD-STE100 Simplified Technical English, Issue 9 (15 January 2025), ASD and the
  STEMG: https://asd-ste100.org. The specification is copyrighted. This repository
  reproduces the mechanics and no part of the text. Request a free copy from ASD.
- GOST R 58049-2017, clause 8.2.3, controlled Russian technical language.
- The English skill follows the approach shown in
  https://github.com/woosal1337/blog/tree/main/videos/ep01-the-cure-for-ai-slop.
  The skill and the linter here are written from scratch and share no code with it.
- https://github.com/talkstream/ru-text is a larger Russian rule set (about 1044
  rules) and works well next to this kit.
- `harness/SKILL.md` is built from
  https://github.com/ai-boost/awesome-harness-engineering (CC0) and the sources it
  lists.

## License

MIT. See `LICENSE`.

## Citation

If you use anti-slop-kit in your research, please cite:

```
ameobius-ai. (2026). anti-slop-kit: Text Quality Analysis Toolkit.
https://gitlab.com/ameobius-ai/anti-slop-kit
```

## Related Projects

Other tools for improving writing quality:

- **[Write Good](https://github.com/btford/write-good)** - Naive linter for English prose
- **[Proselint](https://github.com/amperser/proselint)** - Linter for prose
- **[Hemingway Editor](https://hemingwayapp.com/)** - Writing clarity tool
- **[Grammarly](https://www.grammarly.com/)** - AI writing assistant
- **[LanguageTool](https://languagetool.org/)** - Grammar and style checker

## Roadmap

Direction is set by dogfooding the kit on its own repository. Shipped in
0.4.0: the MCP server, baseline gating, the write-time gate, and the
per-rule off switch.

## Related Zero-Dependency Tools

- [mcp-budget](https://github.com/secwork-hub/mcp-budget) — Zero-dependency Rust CLI & GitHub Action auditing MCP, Skills, and Rules token budgets (`--format github`, `--format html`, redacted secret checks).
- [tg-slopcheck-serverless](https://github.com/secwork-hub/tg-slopcheck-serverless) — Zero-dependency RU/EN AI-slop checker bot & Mini App (`@prfabr_slopcheck_bot`).
- [audio-pack-qc](https://github.com/secwork-hub/audio-pack-qc) — Zero-dependency Rust CLI & GitHub Action for offline WAV BS.1770-4 LUFS, true peak & cover release pack QC.
