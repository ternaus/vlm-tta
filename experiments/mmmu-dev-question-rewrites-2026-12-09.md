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

## Results

No rewrite policy beat same-image repetition after the Holm adjustment: all 12 adjusted p-values are 0.9
or higher, and every 95% interval includes zero. Source revision `b93a161`; scored on 2026-12-10 on all
423 questions with no unanswered call.

| Policy | Gemini | Haiku | Qwen |
| --- | --- | --- | --- |
| `single` | 86.05 | 69.68 | 87.83 |
| `repeat` | 86.94 | 70.69 | 87.94 |
| `text4` | 86.42 | 70.60 | 87.93 |
| `neutral4` | 86.75 | 69.67 | 88.86 |
| `repeat_until` | 86.94 | 70.69 | 87.94 |
| `text4_until` | 86.66 | 70.33 | 87.77 |
| `child` | 84.81 | 67.08 | 86.88 |
| `expert` | 85.40 | 67.97 | 85.87 |
| `neutral` | 85.76 | 66.49 | 88.24 |
| `restated` | 84.87 | 67.67 | 87.65 |

Accuracy in percent. The largest gain over `repeat` is Qwen `neutral4`, +0.92 points (95% interval −0.18 to
+2.13, adjusted p = 1.0). A single rewrite scored below the original wording in 11 of 12 model-style cells;
Qwen `neutral` is the exception. These single-style rows are descriptive, and their samples were drawn on a
different day from the originals. No rewrite policy is a candidate for the held-out protocol on this evidence.

| Bank | Answered | Failed attempts | Reported cost | Median / p95 latency, s |
| --- | --- | --- | --- | --- |
| Gemini | 6,768 | 1,786 (1,719 `overloaded`) | $10.21 | 10.6 / 27.1 |
| Haiku | 6,768 | 1,840 (1,823 `overloaded`) | $15.12 | 10.8 / 27.4 |
| Qwen | 6,768 | 950 (721 `overloaded`, 143 `internal_error`) | $19.06 | 8.4 / 37.9 |

Response caching was off. Failed attempts reported no usage and may have been charged. Five Haiku answers
have no extractable letter. The VM ran for about 5.5 hours.

Raw calls, as release assets:

- [Gemini](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/mmmu-dev-gemini-flash-rewrite-bank-2026-12-09-calls.jsonl),
  SHA-256 `821d86e9e7c437f5efbcb7ab7c8b2c82f5a4f2e929bcde7990b0444f09e824cb`
- [Haiku](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/mmmu-dev-claude-haiku-rewrite-bank-2026-12-09-calls.jsonl),
  SHA-256 `d354034777bd9fdff9633d442fed77814f3b6d1581189572480c86892d039ea3`
- [Qwen](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/mmmu-dev-qwen4-max-rewrite-bank-2026-12-09-calls.jsonl),
  SHA-256 `914d1458614a21867143f4804ea3b6807e95d02518ea1bbca4cec88bc5c351dc`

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
- **The answer banks moved to a GCP VM.** From a laptop, 96 of 103 attempts failed with `WriteTimeout`
  after about 30 seconds. SDK 0.1.19 caps the request write at 30 seconds, whatever `timeout_s` says. A slow
  uplink is the likely cause and was not isolated; the lost attempts may have been charged. The banks run on
  `vlm-tta-mmmu-val-20261114` (`albumentations` project, `us-central1-a`, resized to `e2-standard-2`,
  12-hour run limit) as the systemd unit `vlm-tta-rewrites`, in `~/vlm-tta-rewrites`. A pilot of
  `dev_Art_2` answered every call first. The three banks run side by side. A bank is passed again until all
  6,768 calls are answered, at most 12 times, because the engine rejects some calls as `overloaded`. The VM
  shuts itself down when all three banks end.
