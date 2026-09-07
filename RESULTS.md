# Results

All numbers below are produced by the linters in this repository. The
sample-file scores come from the sample texts in this repository; the skill-eval
scores come from real model output. Reproduce the sample scores with:

```sh
python3 en/ste-lint.py en/samples/baseline.md en/samples/ste.md
python3 ru/ru-ste-lint.py ru/samples/baseline.md ru/samples/utr.md
```

The score is violations per 100 words. Lower is cleaner.

## Method

For each language there is one text written in a typical AI-assistant register
(the baseline) and one rewrite of the same content under the skill rules. Both
texts describe the same cache service and carry the same facts. Only the writing
changes.

## English

| File | Words | Violations | Score | Longest sentence |
| --- | --- | --- | --- | --- |
| `en/samples/baseline.md` | 157 | 47 | 29.94 | 49 words |
| `en/samples/ste.md` | 121 | 1 | 0.83 | 14 words |

An earlier version of this file reported 32.48 for the baseline. That number
counted markup as prose. The linters now remove frontmatter, code, link targets
and URLs before scoring, and the corrected figure was 31.85.

The baseline then moved from 31.85 to 33.12 when the word lists grew. The sample
text was not touched. Five raw hits appeared, but the score rose by two, because
three of the new words (`unlock`, `fast-paced`, `comprehensive`) sit inside
longer phrases the lists already carried. One span is one violation, so those
three add nothing here. Before that rule was in place they would have been
charged twice.

The baseline then dropped from 33.12 to 29.94 when the technical-register
allowlist for nominalization landed, the English mirror of the Russian fix in
issue #33. Five nominalizations built on technical stems no longer count, so
the violations fell from 52 to 47. The sample text was not touched.

## Russian

| File | Words | Violations | Score | Longest sentence |
| --- | --- | --- | --- | --- |
| `ru/samples/baseline.md` | 117 | 39 | 33.33 | 27 words |
| `ru/samples/utr.md` | 94 | 0 | 0.00 | 11 words |

> These Russian numbers are **post-#34**: the technical-register allowlist
> (issue #33) no longer counts nominalizations and participles built on
> technical stems. Pre-fix, the baseline scored 46 / 39.32.

The Russian numbers did not move when the Russian lists grew: none of the new
entries appear in either Russian sample. A lexicon addition that changes no
sample is normal, and it is the reason the samples alone are a smoke test rather
than a measurement.

Baseline by category, per 100 words:

| Category | Count | Per 100 words |
| --- | --- | --- |
| nominalization | 8 | 6.84 |
| participle | 6 | 5.13 |
| clerical | 8 | 6.84 |
| marketing | 5 | 4.27 |
| long_sentence (>20w) | 3 | 2.56 |
| passive_reflexive | 2 | 1.71 |
| passive_short | 2 | 1.71 |
| semicolon | 1 | 0.85 |
| gerund | 1 | 0.85 |
| noun_chain (3+) | 1 | 0.85 |
| ai_slop | 1 | 0.85 |
| hedge | 1 | 0.85 |
| long_paragraph (>6s) | 0 | 0.00 |

Nominalization and participles carry most of the weight in Russian. This differs
from English, where banned words and marketing adjectives dominate. A Russian
anti-slop rule set that only bans words will therefore miss the main problem.

## Skill eval — first live run (2026-08-04)

Everything above is the **linter self-check**: it shows the linter reacts to the
difference between slop and controlled prose. This section is the first **skill
eval**: real model output, scored by the same linters.

Setup: `deepseek-v4-flash-free` via a local OpenAI-compatible gateway,
six tasks per language, four prompt conditions, one generation per cell.
EN 23/24 cells (one timeout on `en-05__banlist`), RU 24/24. The setup and the
gateway recipe: `evals/README.md`.

Mean violations per 100 words, lower is cleaner:

| Language | bare | plain | banlist | skill |
| --- | --- | --- | --- | --- |
| EN | 5.78 | 7.89 | 5.18 | **2.64** |
| RU | 10.73 | 10.70 | 9.59 | **7.22** |

> The RU row is **pre-fix** (linter before PR #34). Re-scored with the
> allowlist: bare 10.73, plain 6.80, banlist 3.63, skill **2.00** — RU skill
> at parity with EN (2.00 vs 2.64), same note as `evals/README.md`.

The skill wins both languages against every control, including the ban list.
That ban-list column is the interesting one: handing the model a word blacklist
helped (5.78 → 5.18 EN, 10.73 → 9.59 RU), but teaching it a writing standard
helped roughly twice as much (→ 2.64 EN, → 7.22 RU). The `plain` condition made
English *worse* than bare, which matches the source experiment's warning that
any instruction is not automatically better than none.

## Limits of these numbers

Read this section before you quote the deltas.

1. Two texts per language is a smoke test. It shows the linter reacts to the
   difference between slop and controlled prose. It does not measure how much a
   model improves across real tasks.
2. A real evaluation needs several tasks, several models, and a condition that
   is not the skill (for example: a plain instruction to write clearly). Without
   that control, the delta may only show that the rewrite was written to satisfy
   the linter.
3. The linters match regular expressions. They produce false positives, and a
   writer can lower the score without improving the text.
4. A score of 0 says nothing about accuracy, completeness, or usefulness.
5. The baseline score is not a constant. It moves when the lists move, as it did
   above. Compare texts scored by the same version of the linter, and treat any
   number quoted here as tied to the commit that produced it.
6. The first skill eval is one model with one generation per cell. The linter
   and SKILL.md also share a vocabulary, so part of the skill delta is "the
   model avoided the words the linter greps for". Repeated runs and a held-out
   rule category are the controls for that; see issue #1.

## Regression protection

`tests/test_linters.py` asserts the shape of these results:

- each baseline scores above 20 per 100 words
- each clean sample scores below 2 per 100 words
- each clean sample keeps every sentence at 20 words or fewer

The tests pin the shape rather than the exact score, so a lexicon addition that
moves the baseline by a point does not fail the build, while a change that
collapses the gap between slop and clean prose does.

CI also runs both linters against the clean samples with `--max 2`, so a change
to a rule that quietly breaks the samples fails the build.

## Open work

- Repeat the eval with three generations per cell and at least one more model,
  and commit the raw generations under `evals/runs/`. The first run (2026-08-04)
  is a single sample per cell from a single model.
- Build an approved-word dictionary for Russian, similar in role to the STE
  controlled vocabulary.

## Detection benchmark (2026-09-05)

`evals/detection_benchmark.py` measures how each kit signal separates
AI-generated text from human text, against the naive baselines users
reach for first (banned wordlists). AUROC is rank separation (higher
score = more AI-like); TPR is the detection rate at a false-positive
budget of 10%, with the actual FPR shown next to it. Signals undefined
on short texts are excluded per-signal, not imputed (coverage column).

### The era ladder

Public labeled corpora lag the frontier. GPT-6 Astra went public on
2026-09-03; no public labeled corpus exists yet for the GPT-5/GPT-6
generation, so the current generation is reachable only by generating
text - which is what this kit's `evals/run.py` harness does against any
OpenAI-compatible endpoint, and `scripts/corpus_from_evals_run.py` turns
such a run into a benchmark corpus. The ladder today has four rungs -
HC3 (GPT-3.5, collected early 2023), Defactify (NYT articles
regenerated by GPT-4o, Gemma-2, Mistral, Qwen, Llama, Yi;
arXiv:2510.22874), MAGE sci_gen (arXiv-style abstracts continued by
GPT-3.5-turbo; arXiv:2305.13242), and GPT-6 Astra (bare en cells
generated for this rung on 2026-09-06 - the first current-generation
measurement, and the one the recipe at the end of this section
anticipates) - three eras, four registers. Corpora are measured, never
committed (HC3 is CC BY-NC-SA; MAGE is Apache-2.0; Defactify's card
states no license as of 2026-09-06 - measurement only: fetched at run
time, only aggregate statistics published).

### HC3, GPT-3.5-era (250 + 250 Q&A answers)

| signal | what it measures | AUROC | TPR @ FPR<=10% | actual FPR | mean AI | mean human | coverage |
|---|---|---|---|---|---|---|---|
| `burstiness` | kit: uniform sentence rhythm | 0.899 | 62.0% | 9.6% | 0.596 | 0.302 | 80% |
| `rulepack_total` | kit: en rulepack violations/100w | 0.731 | 27.2% | 10.0% | 8.983 | 6.655 | 100% |
| `kobak_tier2` | kit: Kobak tier-2 style words/100w | 0.695 | 34.8% | 9.6% | 3.741 | 2.467 | 100% |
| `starter_repetition` | kit: repeated sentence heads | 0.641 | 35.8% | 9.7% | 0.099 | 0.036 | 79% |
| `list_ratio` | kit: list-item lines share | 0.533 | 0.0% | 1.6% | 0.055 | 0.016 | 100% |
| `banlist` | baseline: evals banlist hits/100w | 0.518 | 5.2% | 1.6% | 0.029 | 0.006 | 100% |
| `signature_claude` | kit: Claude-4.x signature matches | 0.516 | 3.6% | 0.4% | 0.036 | 0.004 | 100% |
| `gptzero_markers` | baseline: GPTZero markers/100w | 0.508 | 0.0% | 0.0% | 0.008 | 0.0 | 100% |
| `kobak_tier1` | kit: Kobak tier-1 markers/100w | 0.498 | 0.8% | 1.2% | 0.004 | 0.003 | 100% |
| `staccato_punchlines` | kit: staccato punchline stacks | 0.497 | 0.0% | 0.6% | 0.0 | 0.006 | 80% |
| `em_dash` | kit: em-dashes/1000w | 0.492 | 0.0% | 1.6% | 0.0 | 0.081 | 100% |

(corpus: corpus-hc3.jsonl, 500 texts)

### Defactify, GPT-4o (200 + 200 long-form articles)

| signal | what it measures | AUROC | TPR @ FPR<=10% | actual FPR | mean AI | mean human | coverage |
|---|---|---|---|---|---|---|---|
| `kobak_tier2` | kit: Kobak tier-2 style words/100w | 0.981 | 97.5% | 10.0% | 5.927 | 2.182 | 100% |
| `kobak_tier1` | kit: Kobak tier-1 markers/100w | 0.924 | 87.5% | 6.0% | 0.342 | 0.01 | 100% |
| `burstiness` | kit: uniform sentence rhythm | 0.858 | 64.0% | 9.5% | 0.333 | 0.084 | 97% |
| `rulepack_total` | kit: en rulepack violations/100w | 0.823 | 43.0% | 7.5% | 9.244 | 6.788 | 100% |
| `gptzero_markers` | baseline: GPTZero markers/100w | 0.721 | 46.5% | 3.5% | 0.131 | 0.004 | 100% |
| `list_ratio` | kit: list-item lines share | 0.684 | 41.5% | 7.0% | 0.111 | 0.005 | 100% |
| `banlist` | baseline: evals banlist hits/100w | 0.615 | 36.0% | 10.0% | 0.084 | 0.026 | 100% |
| `signature_claude` | kit: Claude-4.x signature matches | 0.500 | 0.0% | 0.0% | 0.0 | 0.0 | 100% |
| `em_dash` | kit: em-dashes/1000w | 0.497 | 5.0% | 10.0% | 1.938 | 2.551 | 100% |
| `staccato_punchlines` | kit: staccato punchline stacks | 0.489 | 0.0% | 2.1% | 0.0 | 0.021 | 97% |
| `starter_repetition` | kit: repeated sentence heads | 0.406 | 1.0% | 8.5% | 0.064 | 0.126 | 97% |

(corpus: corpus-defactify-gpt4o.jsonl, 400 texts)

### Defactify, Gemma-2-9B (150 + 150 long-form articles)

| signal | what it measures | AUROC | TPR @ FPR<=10% | actual FPR | mean AI | mean human | coverage |
|---|---|---|---|---|---|---|---|
| `kobak_tier2` | kit: Kobak tier-2 style words/100w | 0.917 | 80.0% | 10.0% | 5.161 | 2.168 | 100% |
| `burstiness` | kit: uniform sentence rhythm | 0.848 | 63.3% | 9.8% | 0.373 | 0.091 | 98% |
| `kobak_tier1` | kit: Kobak tier-1 markers/100w | 0.753 | 54.0% | 6.0% | 0.272 | 0.01 | 100% |
| `rulepack_total` | kit: en rulepack violations/100w | 0.719 | 32.7% | 8.0% | 8.326 | 6.78 | 100% |
| `gptzero_markers` | baseline: GPTZero markers/100w | 0.680 | 38.7% | 4.0% | 0.155 | 0.005 | 100% |
| `list_ratio` | kit: list-item lines share | 0.624 | 30.7% | 8.0% | 0.11 | 0.007 | 100% |
| `banlist` | baseline: evals banlist hits/100w | 0.535 | 19.3% | 10.0% | 0.063 | 0.026 | 100% |
| `signature_claude` | kit: Claude-4.x signature matches | 0.503 | 0.0% | 0.0% | 0.007 | 0.0 | 100% |
| `staccato_punchlines` | kit: staccato punchline stacks | 0.489 | 0.0% | 2.1% | 0.0 | 0.021 | 98% |
| `starter_repetition` | kit: repeated sentence heads | 0.474 | 0.7% | 9.8% | 0.079 | 0.113 | 98% |
| `em_dash` | kit: em-dashes/1000w | 0.296 | 0.0% | 10.0% | 0.038 | 2.313 | 100% |

(corpus: corpus-defactify-gemma.jsonl, 300 texts)

### MAGE, GPT-3.5-era scientific abstracts (95 + 95 continuations)

| signal | what it measures | AUROC | TPR @ FPR<=10% | actual FPR | mean AI | mean human | coverage |
|---|---|---|---|---|---|---|---|
| `kobak_tier2` | kit: Kobak tier-2 style words/100w | 0.726 | 25.3% | 9.5% | 6.675 | 4.773 | 100% |
| `burstiness` | kit: uniform sentence rhythm | 0.682 | 26.5% | 9.3% | 0.591 | 0.496 | 89% |
| `starter_repetition` | kit: repeated sentence heads | 0.574 | 20.5% | 9.3% | 0.055 | 0.022 | 89% |
| `banlist` | baseline: evals banlist hits/100w | 0.536 | 12.6% | 7.4% | 0.091 | 0.048 | 100% |
| `kobak_tier1` | kit: Kobak tier-1 markers/100w | 0.527 | 9.5% | 4.2% | 0.065 | 0.022 | 100% |
| `signature_claude` | kit: Claude-4.x signature matches | 0.521 | 6.3% | 2.1% | 0.063 | 0.021 | 100% |
| `rulepack_total` | kit: en rulepack violations/100w | 0.503 | 9.5% | 9.5% | 10.059 | 9.99 | 100% |
| `gptzero_markers` | baseline: GPTZero markers/100w | 0.500 | 1.1% | 1.1% | 0.004 | 0.002 | 100% |
| `staccato_punchlines` | kit: staccato punchline stacks | 0.500 | 0.0% | 0.0% | 0.0 | 0.0 | 89% |
| `em_dash` | kit: em-dashes/1000w | 0.500 | 0.0% | 0.0% | 0.0 | 0.0 | 100% |
| `list_ratio` | kit: list-item lines share | 0.500 | 0.0% | 0.0% | 0.0 | 0.0 | 100% |

(corpus: corpus-mage-sci.jsonl, 190 texts)

(corpus: corpus-mage-sci.jsonl, 190 texts; machine texts carry the
published 30-word human opening - the continuation protocol)

- **The rulepack dies on this register.** `rulepack_total` 0.503,
  mean AI 10.06 vs human 9.99 violations per 100 words:
  peer-review-style human abstracts are as rulepack-dense as GPT-3.5
  continuations - the rules flag the formality of academic prose, not
  machine-ness. Same era as HC3 (0.731 there): the register moved the
  number, not the era. Thresholds must be read against the domain.
- **Lexical slop survives the register.** `kobak_tier2` 0.726 (means
  6.68 vs 4.77 per 100w) - style words stay AI-leaning even when
  humans write formally. Consistent with the per-rule view: lexical
  rules are the stable layer, structural rules encode register.
- **`burstiness` halves: 0.899 (HC3 Q&A) -> 0.682.** Uniform sentence
  rhythm is partly a register property; human abstracts are
  rhythmically uniform too.
- **Format signals have nothing to say:** `em_dash`, `list_ratio`,
  `staccato_punchlines` all 0.500 with zero hits - abstracts are
  single-paragraph prose without lists or dashes.
- **Floor caveats:** 95 + 95 texts (the machine pool holds 96), one
  domain slice, one model; GPT-3.5 imitating the most-edited human
  register there is. Read as a floor.

### GPT-6 Astra, current-gen bare (30 + 200 long-form articles)

First current-generation rung, measured 2026-09-06. Machine side: 30
bare en cells from `evals/run.py --model gpt-6-astra`. Human side: the
same 200 Defactify NYT articles as the GPT-4o and Gemma rungs, so the
primary view below is directly comparable to those two. Astra's
providers returned `auth_unavailable` on re-run, so the cells were
scored offline from the saved run - no regeneration, no re-billing.

Primary - clean provenance, Defactify-NYT humans (provenance-clean like
the GPT-4o rung; genre-mismatched to astra's software-doc output):

| signal | what it measures | AUROC | TPR @ FPR<=10% | actual FPR | mean AI | mean human | coverage |
|---|---|---|---|---|---|---|---|
| `list_ratio` | kit: list-item lines share | 0.925 | 86.7% | 6.5% | 0.327 | 0.005 | 100% |
| `em_dash` | kit: em-dashes/1000w | 0.724 | 36.7% | 10.0% | 6.015 | 2.187 | 100% |
| `burstiness` | kit: uniform sentence rhythm | 0.553 | 16.7% | 10.0% | 0.121 | 0.089 | 84% |
| `signature_claude` | kit: Claude-4.x signature matches | 0.500 | 0.0% | 0.0% | 0.0 | 0.0 | 100% |
| `kobak_tier1` | kit: Kobak tier-1 markers/100w | 0.492 | 3.3% | 5.0% | 0.011 | 0.009 | 100% |
| `staccato_punchlines` | kit: staccato punchline stacks | 0.488 | 0.0% | 2.4% | 0.0 | 0.024 | 84% |
| `gptzero_markers` | baseline: GPTZero markers/100w | 0.485 | 0.0% | 3.0% | 0.0 | 0.004 | 100% |
| `kobak_tier2` | kit: Kobak tier-2 style words/100w | 0.471 | 6.7% | 10.0% | 1.91 | 2.08 | 100% |
| `banlist` | baseline: evals banlist hits/100w | 0.445 | 0.0% | 10.0% | 0.0 | 0.02 | 100% |
| `rulepack_total` | kit: en rulepack violations/100w | 0.361 | 0.0% | 10.0% | 5.687 | 6.725 | 100% |
| `starter_repetition` | kit: repeated sentence heads | 0.291 | 0.0% | 10.0% | 0.032 | 0.125 | 84% |

(corpus: corpus-astra-defactifyhuman.jsonl, 230 texts)

Triangulation - the SAME 30 cells against a genre-matched but
provenance-contaminated pool (81 tools/*/README docs, themselves listy
and em-dash-heavy):

| signal | what it measures | AUROC | TPR @ FPR<=10% | actual FPR | mean AI | mean human | coverage |
|---|---|---|---|---|---|---|---|
| `burstiness` | kit: uniform sentence rhythm | 0.701 | 33.3% | 9.1% | 0.121 | 0.03 | 91% |
| `list_ratio` | kit: list-item lines share | 0.619 | 33.3% | 9.9% | 0.327 | 0.214 | 100% |
| `kobak_tier2` | kit: Kobak tier-2 style words/100w | 0.593 | 20.0% | 9.9% | 1.91 | 1.691 | 100% |
| `rulepack_total` | kit: en rulepack violations/100w | 0.523 | 3.3% | 9.9% | 5.687 | 5.687 | 100% |
| `signature_claude` | kit: Claude-4.x signature matches | 0.500 | 0.0% | 0.0% | 0.0 | 0.0 | 100% |
| `gptzero_markers` | baseline: GPTZero markers/100w | 0.494 | 0.0% | 1.2% | 0.0 | 0.0 | 100% |
| `kobak_tier1` | kit: Kobak tier-1 markers/100w | 0.493 | 3.3% | 4.9% | 0.011 | 0.001 | 100% |
| `em_dash` | kit: em-dashes/1000w | 0.442 | 0.0% | 9.9% | 6.015 | 9.073 | 100% |
| `staccato_punchlines` | kit: staccato punchline stacks | 0.416 | 0.0% | 0.0% | 0.0 | 0.169 | 91% |
| `banlist` | baseline: evals banlist hits/100w | 0.370 | 0.0% | 9.9% | 0.0 | 0.025 | 100% |
| `starter_repetition` | kit: repeated sentence heads | 0.195 | 0.0% | 9.1% | 0.032 | 0.126 | 90% |

(corpus: corpus-astra.jsonl, 111 texts)

- **The lexical layer collapsed on this generation.** Against GPT-4o on
  the same NYT humans: `kobak_tier1` mean 0.342 -> 0.011 /100w (31x),
  `kobak_tier2` 5.927 -> 1.91 (3x, now below the human 2.08),
  `rulepack_total` 9.244 -> 5.687 (below human 6.725, AUROC 0.361 -
  inverted), `banlist` 0.084 -> 0.0, `gptzero_markers` 0.131 -> 0.0
  (astra no longer emits these at all). Every lexical detector that
  separated GPT-4o is at or below chance here.
- **The tells moved to structure.** `list_ratio` 0.925 (86.7% TPR at
  6.5% FPR) is the best single detector on any rung of this ladder;
  `em_dash` 0.724 at mean 6.015/1000w is an era-high (~3x the NYT
  humans). Astra writes listy, dash-heavy prose with near-zero lexical
  slop - the inverse of the GPT-4o profile.
- **The mean-AI column is identical across both views** (0.327, 6.015,
  1.91, 5.687, 0.011 ...): mean_ai is computed on the AI cells alone,
  so it is human-pool-independent - the only clean cross-era quantity,
  and the basis for the GPT-4o deltas above. AUROC is NOT
  pool-independent, which is exactly what the two views show.
- **Human-pool provenance flips two signals.** The contaminated README
  pool masks `list_ratio` (0.925 -> 0.619: READMEs are themselves
  listy) and inverts `em_dash` (0.724 -> 0.442: READMEs out-dash astra
  9.07 vs 6.02). Genre-match is not provenance-match; state the human
  pool per rung or the structure tells read backwards.
- **Floor caveats:** 30 machine cells (en-07's 20 cells were lost to
  freebie-provider auth exhaustion mid-run), one model, bare condition
  only, cross-genre human pool, astra mean ~242 words vs the NYT
  humans, scored offline from a saved run. A first current-gen floor,
  not a calibrated threshold. Per-rule (`--rules`) view not yet run for
  this rung - the MAGE per-rule table landed as a separate follow-up,
  the same path applies here.

### Reading across eras and models

- **The current generation inverts the ladder.** On GPT-6 Astra (above)
  every lexical detector that separated GPT-4o sits at or below chance,
  and the surviving tells are structural - `list_ratio` 0.925,
  `em_dash` 0.724. The kit's lexical layer is calibrated on GPT-3.5/4
  text; on 2026-generation prose the structure signals, not the
  wordlists, carry detection.
- **The focal markers are the GPT-4 generation - measured, not
  assumed.** `kobak_tier1` (delve, realm, showcasing) sits at chance on
  GPT-3.5 text (0.498) and jumps to 0.924 AUROC / 87.5% TPR on GPT-4o -
  exactly the Kobak et al. finding that these words exploded with
  GPT-4 in 2023, reproduced by this kit's own lexicon on public data.
- **Tier-2 style vocabulary is the sturdiest lexical layer - until the
  current generation:** 0.695 (GPT-3.5) -> 0.981 (GPT-4o) -> 0.917
  (Gemma-2-9B) -> 0.471 (GPT-6 Astra). Function-word excess (this,
  into, across) separates every generation through GPT-4o, at up to
  97.5% detection with 10% false positives; on Astra the tier-2 mean
  (1.91/100w) falls BELOW the human pool (2.08) - the sturdiest lexical
  layer broke.
- **Structure is stable across the three public corpora, not across the
  generation gap:** uniform rhythm (burstiness) holds 0.85-0.90 on HC3,
  GPT-4o and Gemma alike, then drops to 0.553 on Astra (mean 0.121, an
  era-low).
- **The em-dash tell is model-flavored, not universal.** On
  GPT-4o-vs-NYT it is chance (journalists dash more: 2.55 vs 1.94 per
  1000 words); Gemma-2-9B almost never dashes (0.038) against the same
  humans (2.31) - AUROC 0.296; GPT-6 Astra dashes heavily (6.015, an
  era-high) and separates at 0.724 against those same NYT humans. Three
  model families, three opposite em-dash profiles - an em-dash rule
  tuned on one transfers poorly; this is what per-pattern sources and
  calibration dates are for.
- **Model signatures are model-specific by design:** the Claude-4.x
  signature never fires on GPT-4o or Gemma text (0.500) - attribution
  evidence stays narrow instead of flavoring every detection.
- **Domain shifts signals:** starter repetition separates short Q&A
  (0.641) but is below chance on long-form journalism; signals must be
  read against the domain, and the coverage column shows where a signal
  had nothing to say.
- **Naive wordlists lose everywhere:** banlist 0.518 / 0.615 / 0.535 -
  below every kit layer that matters, in every era measured; on Astra
  0.445 with mean 0.0, the model emits no banned words at all, so the
  wordlist has nothing to catch.
- **False positives on professional human prose:** on NYT articles a
  `--max 10` gate flags 4.0% of human texts (32.0% of GPT-4o
  regenerations); the FPR<=10% operating point is 9.27 violations per
  100 words. On HC3 Q&A the same gate flags 11.2% of human answers.
  Domain matters for thresholds; the per-rule view follows.

### Per-rule false positives (en rulepack)

`--rules` breaks the rulepack down per rule: mean hits per 100 words
per class, the AUROC of the single rule (every text scores every rule,
0.0 when it does not fire - means and AUROC are computed over the whole
class, never only over firing texts), and the flag rate - the share of
texts with at least one hit. The human flag rate is the per-rule
false-positive rate: what a user gating on that one rule would burn.

HC3 (GPT-3.5-era Q&A):

| rule | mean AI /100w | mean human /100w | AUROC | AI flagged | human flagged |
|---|---|---|---|---|---|
| `long_sentence(>20w)` | 2.505 | 1.894 | 0.728 | 99.2% | 95.2% |
| `nominalization` | 2.117 | 1.585 | 0.594 | 88.4% | 74.8% |
| `modal_hedge` | 1.222 | 1.02 | 0.530 | 70.8% | 69.2% |
| `passive_voice` | 1.568 | 0.94 | 0.656 | 84.4% | 64.0% |
| `contraction` | 0.786 | 0.685 | 0.516 | 57.2% | 56.0% |
| `long_paragraph(>6s)` | 0.421 | 0.264 | 0.675 | 80.8% | 54.0% |
| `ing_main_verb` | 0.121 | 0.12 | 0.510 | 18.0% | 16.0% |
| `semicolon` | 0.004 | 0.059 | 0.442 | 0.4% | 12.0% |
| `banned_word` | 0.179 | 0.056 | 0.588 | 27.6% | 11.2% |
| `marketing_adjective` | 0.027 | 0.022 | 0.502 | 4.4% | 4.0% |
| `ai_slop` | 0.036 | 0.008 | 0.522 | 6.0% | 1.6% |

(corpus: corpus-hc3.jsonl, 500 texts; per-rule view of the en rulepack)

Defactify, GPT-4o (long-form journalism):

| rule | mean AI /100w | mean human /100w | AUROC | AI flagged | human flagged |
|---|---|---|---|---|---|
| `long_paragraph(>6s)` | 0.016 | 0.297 | 0.018 | 3.0% | 99.5% |
| `contraction` | 1.057 | 1.733 | 0.322 | 95.0% | 97.5% |
| `nominalization` | 4.713 | 2.278 | 0.887 | 100.0% | 97.0% |
| `long_sentence(>20w)` | 2.064 | 1.158 | 0.837 | 100.0% | 89.5% |
| `passive_voice` | 0.526 | 0.614 | 0.452 | 90.5% | 86.0% |
| `modal_hedge` | 0.257 | 0.45 | 0.382 | 60.0% | 67.5% |
| `ing_main_verb` | 0.197 | 0.258 | 0.499 | 60.0% | 59.5% |
| `semicolon` | 0.063 | 0.091 | 0.527 | 30.5% | 23.0% |
| `marketing_adjective` | 0.221 | 0.06 | 0.722 | 62.5% | 21.0% |
| `banned_word` | 0.128 | 0.015 | 0.711 | 50.0% | 11.0% |
| `ai_slop` | 0.101 | 0.005 | 0.694 | 42.0% | 5.0% |

(corpus: corpus-defactify-gpt4o.jsonl, 400 texts; per-rule view of the en rulepack)

MAGE, GPT-3.5-era scientific abstracts (continuations of abstract
openings; machine texts carry the published 30-word human prefix):

| rule | mean AI /100w | mean human /100w | AUROC | AI flagged | human flagged |
|---|---|---|---|---|---|
| `nominalization` | 5.137 | 5.23 | 0.493 | 97.9% | 100.0% |
| `long_sentence(>20w)` | 2.41 | 2.308 | 0.534 | 98.9% | 97.9% |
| `passive_voice` | 1.228 | 1.26 | 0.486 | 78.9% | 85.3% |
| `long_paragraph(>6s)` | 0.315 | 0.334 | 0.461 | 62.1% | 64.2% |
| `banned_word` | 0.194 | 0.216 | 0.468 | 23.2% | 31.6% |
| `modal_hedge` | 0.266 | 0.192 | 0.546 | 31.6% | 21.1% |
| `marketing_adjective` | 0.196 | 0.13 | 0.521 | 23.2% | 18.9% |
| `contraction` | 0.218 | 0.123 | 0.522 | 21.1% | 16.8% |
| `ing_main_verb` | 0.079 | 0.103 | 0.482 | 13.7% | 16.8% |
| `semicolon` | 0.005 | 0.089 | 0.458 | 1.1% | 9.5% |
| `ai_slop` | 0.011 | 0.006 | 0.505 | 2.1% | 1.1% |

(corpus: corpus-mage-sci.jsonl, 190 texts; per-rule view of the en rulepack)

Reading:

- **No single rule is a usable boolean gate.** The most trigger-happy
  rules flag 54-100% of human texts in their domain (nominalization
  flags every single human abstract). The rulepack earns its
  separation as a weighted sum (composite AUROC 0.731 on HC3, 0.823 on
  GPT-4o - and 0.503 on abstracts), not as individual triggers;
  `--max` gates the sum, never a rule.
- **Structural rules encode register, not AI-ness.** Between Q&A and
  journalism they flip or die: long_paragraph 0.675 on Q&A -> 0.018 on
  NYT (nearly perfectly inverted - journalists write long paragraphs,
  GPT-4o does not); contraction 0.516 -> 0.322, passive_voice 0.656 ->
  0.452, modal_hedge 0.530 -> 0.382, semicolon 0.442 -> 0.527. A
  structural rule tuned on one domain is a liability in another.
- **Lexical rules are the stable layer on GPT-4o long-form:**
  nominalization 0.887, long_sentence 0.837, marketing_adjective
  0.722, banned_word 0.711, ai_slop 0.694 - with human flag rates of
  5-21%. On GPT-3.5 Q&A the same lexical rules sit at 0.502-0.594:
  the era effect again, consistent with the tier-1/tier-2 story.
- **The scientific register kills even the lexical layer.** On
  abstracts every rule of the pack sits at 0.458-0.546: banned_word
  is INVERTED (0.468 - human abstracts carry more banned words per
  100 words than GPT-3.5 continuations), ai_slop is dead at 0.505.
  The "stable layer" is register-stable, not universal. What does
  survive this register is outside the rulepack: the kobak_tier2
  signal (tier-2 style vocabulary - delve, crucial, showcase) holds
  0.726 on the same corpus. The tier-2 vocabulary is the AI-tell;
  the rulepack's lists overlap with academic diction itself.
- **Semicolons mark humans in Q&A and in abstracts** (0.442 and 0.458:
  ChatGPT and its continuations almost never use them - 0.4% and 1.1%
  flagged, humans 12% and 9.5%) - a rule can carry signal in the
  opposite direction of its slop intent.

Reproduce (corpora are fetched, not committed):

```sh
python3 scripts/fetch_hc3_corpus.py --out corpus-hc3.jsonl
python3 evals/detection_benchmark.py --corpus corpus-hc3.jsonl
python3 scripts/fetch_defactify_corpus.py --out corpus-gpt4o.jsonl --models GPT-4o
python3 evals/detection_benchmark.py --corpus corpus-gpt4o.jsonl
python3 scripts/fetch_mage_corpus.py --out corpus-mage-sci.jsonl
python3 evals/detection_benchmark.py --corpus corpus-mage-sci.jsonl
python3 evals/detection_benchmark.py --corpus corpus-mage-sci.jsonl --rules
python3 evals/detection_benchmark.py --corpus corpus-gpt4o.jsonl --rules
# the GPT-6 Astra rung above, with an API key:
python3 evals/run.py --model gpt-6-astra --lang en
python3 scripts/fetch_defactify_corpus.py --out defactify.jsonl --models GPT-4o
# corpus_from_evals_run.py reads EVERY --human-jsonl row as human (no label
# filter), so pre-filter the fetched Defactify rows down to the human side:
python3 -c 'import json
for r in map(json.loads, open("defactify.jsonl")):
    if r["label"] == "human":
        print(json.dumps(r))' > human-defactify.jsonl
python3 scripts/corpus_from_evals_run.py --run evals/runs/<stamp> \
    --human-jsonl human-defactify.jsonl --condition bare \
    --out corpus-astra-defactifyhuman.jsonl
python3 evals/detection_benchmark.py --corpus corpus-astra-defactifyhuman.jsonl
```
