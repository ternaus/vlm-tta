# Question rewrites as test-time augmentation, on development questions

[Rewrite configuration](mmmu-dev-question-rewrites-2026-12-09.toml) ·
[Comparison configuration](mmmu-dev-rewrite-comparison-2026-12-09.toml) ·
[Rewriter](../scripts/rewrite_questions.py) ·
[Runner](../scripts/run_answer_bank.py) ·
[Scoring script](../scripts/analyze_held_out.py) ·
[Development findings](../docs/findings-development-2026-12-06.md)

**Status.** Written on 2026-12-09, before any rewrite or answer call of this
experiment. It uses development questions only. The frozen held-out protocol is
unchanged. A rewrite policy reaches the held-out questions only through a separate
frozen protocol, written after this experiment and before any held-out call.

**Question.** Image views gave no gain in the development banks, which points to
errors in reasoning more than in reading the image. Does varying the wording of
the question, with the original image, give a vote more useful disagreement than
repeating the same question?

## What changes

The answer calls send the original images and the benchmark prompt. Only the
question sentence changes. The options and the answer instruction stay as the
benchmark gives them, so a rewrite cannot rename an option or shift a letter.

Four rewrites of each question, written once by Gemini 3 Flash Preview at
temperature 0 and reused for all three answering models:

| Style | Instruction in short |
| --- | --- |
| `child` | For a ten-year-old: short sentences, everyday words, technical terms explained |
| `expert` | As a professional in the field would phrase it, with its precise terms |
| `neutral` | Different words, same register and detail; the control for any rewriting |
| `restated` | Two short parts: what is given, then what is asked |

Every instruction keeps numbers, units, names and image references and forbids
solving the question, hinting at the answer or adding options. The rewriter sees
no image and no options, so it cannot answer from either. The full wording is in
the configuration.

MMMU gives the question as text next to the image, so no OCR call is needed. A
benchmark whose task is drawn inside the image would need one reading call per
question, which could also be cached.

## Steps and checks

1. **Rewrite.** 423 questions × 4 styles = 1,692 text-only calls. The rewriter's
   instructions may be revised after reading rewrites and before any answer call;
   revisions are listed under Deviations. No answer is known at that point, so the
   revisions cannot be tuned to accuracy.
2. **Check each rewrite mechanically.** A rewrite is flagged when it is empty,
   contains `ANSWER:`, drops a number of the original, or drops an `<image N>`
   reference. A flagged rewrite is kept and counted, not retried.
3. **Pin the table.** `rewrites.csv` is 1.5 MB, over the repository's file-size limit,
   so it is a release asset like the raw calls. Its SHA-256 goes into each answer
   configuration, so the answers are tied to the exact text.
4. **Answer.** Each model answers every question in each of the four styles,
   four samples each: 6,768 calls a model, 20,304 in all. The original-view
   samples come from the existing development banks, so they were drawn on other
   days. Drift between days is a known difference between the arms.
5. **Score** with `analyze_held_out.py`: 30 policies, 12 primary comparisons.

## Policies and primary comparisons

`text4` is the original plus the `child`, `expert` and `restated` rewrites.
`neutral4` is the original plus three separate `neutral` rewrites. `repeat` is four
samples of the original. Each one runs as a vote of four, and as a stop once two
answers agree (`_until`).

| Comparison | Reads as |
| --- | --- |
| `text4` over `repeat` | Do varied wordings beat repeated asking? |
| `text4_until` over `repeat_until` | The same with the stopping rule |
| `neutral4` over `repeat` | Does any rewriting help, whatever its style? |
| `text4` over `neutral4` | Does the style add to rewriting? |

Each comparison runs for Gemini, Haiku and Qwen: 12 comparisons, with paired
bootstrap intervals and Holm-adjusted sign-flip permutation tests, as in the
held-out protocol. The single-style policies (`G_child` and so on) are descriptive:
they show which style helps or hurts alone.

With 423 questions, the experiment is exploratory. A difference below about 2
points will not be reliably detected. Treat a gain as a candidate for the
held-out protocol and a null result as no evidence for or against a small effect.

## Cost

Prices are the mean cost of an original-view call in the existing banks; the
rewritten prompts differ in length, so expect about ±15%.

| Step | Calls | Per call | Estimate | Budget |
| --- | --- | --- | --- | --- |
| Rewrites (Gemini) | 1,692 | under $0.001 | about $1 | $5 |
| Gemini answers | 6,768 | $0.00149 | $10.1 | $14 |
| Haiku answers | 6,768 | $0.00221 | $15.0 | $20 |
| Qwen answers | 6,768 | $0.00272 | $18.4 | $25 |
| Total | 21,996 | | about $45 | $64 |

Run side by side at the development banks' concurrency, the answers take about
five hours. Actual cost, retries and the share of unanswered calls are recorded
here after each step.

## Result of step 1

All 1,692 rewrites were made for $0.41, with one `internal_error` retried; the two
earlier tests cost under $0.01 more. The checks flagged 61 rewrites (3.6%), all but
six for a dropped number:

| Style | Flagged of 423 | Mean length, characters |
| --- | --- | --- |
| `child` | 17 | 317 |
| `expert` | 18 | 255 |
| `neutral` | 4 | 225 |
| `restated` | 21 | 167 |

The original questions average 211 characters. Reading the flagged list shows that
some flags are only a changed number format, such as `$5000` written `5,000`. The
flagged rewrites stay in the table.

## Risks

- **A rewrite changes the question.** The checks catch lost numbers and image
  references, not a changed meaning. The `child` style is the likeliest to drop a
  condition. The counts of flagged rewrites are reported, and the scoring script
  repeats each comparison without questions that have an unanswered call.
- **Same-family rewriting.** Gemini rewrote the text that Gemini also answers.
  Results are reported by family, so any advantage of the shared phrasing shows
  only in the Gemini rows.
- **Calls cut by the server.** A call that exceeds the server's 92 s limit is
  recorded as a failure and rerun, as in earlier banks.

## Run

```bash
uv run --locked python -u -m scripts.rewrite_questions run experiments/mmmu-dev-question-rewrites-2026-12-09.toml experiments/results/mmmu-dev-question-rewrites-2026-12-09
```

Then read the flagged counts and a sample of the rewrites, commit `rewrites.csv`,
and add its hash to the three answer configurations. Each answer bank runs with
`scripts.run_answer_bank run`, and the scoring command is:

```bash
uv run --locked python -m scripts.analyze_held_out experiments/mmmu-dev-rewrite-comparison-2026-12-09.toml experiments/results/mmmu-dev-rewrite-comparison-2026-12-09/summary.json
```

## Deviations

- **Before any answer call:** a two-question test of the rewriter (8 calls, $0.0013) showed an `expert`
  rewrite that turned "which picture" into "identify the artifacts", and `child` rewrites with markdown.
  All four instructions now require the same ask in the same form and no formatting symbols.
  A second test showed that a ban on markdown made the model drop the angle brackets of `<image 1>`
  (12 of 16 flagged), so the instructions now say to keep them.
