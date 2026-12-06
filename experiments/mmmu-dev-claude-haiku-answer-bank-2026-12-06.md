# Answer bank on a second model family: four views × four samples

[Configuration](mmmu-dev-claude-haiku-answer-bank-2026-12-06.toml) ·
[Script](../scripts/run_answer_bank.py) ·
[Gemini answer bank](mmmu-dev-gemini-flash-answer-bank-2026-12-05.md) ·
[Second-family probe](mmmu-dev-second-family-probe-2026-12-05.md) ·
[Results](results/mmmu-dev-claude-haiku-answer-bank-2026-12-06/)

The Gemini bank found that no view beats the original and that voting over
views does not beat voting over samples. The study must show that on a second
model family. This experiment records the same bank on Claude Haiku 4.5, one of the
candidates of the [second-family probe](mmmu-dev-second-family-probe-2026-12-05.md),
and replays the same policies.

**Hypothesis.** The Gemini findings hold on a second family: no view beats the
original, view votes do not beat sample votes of matching cost, and stopping
at two agreeing answers matches four calls at about half the cost.

## What differs from the Gemini bank

Everything but the model is the bank's: 423 questions at the same pinned
revisions and the same sorted-ID hash, the four views, four samples, the
published vote's prompt, web search off, temperature 0.7, 4,096 output
tokens, no cache, the same answer pattern. Two things differ:

- **No seed.** The model rejects the `seed` parameter with an
  `internal_error`, as GPT-5-mini rejected `temperature` in the probe, so the
  four samples differ by temperature alone (`seeded = false`). Calls are
  independent either way, and the runner still orders them by a fixed
  hash.
- **Model text.** `/openrouter/anthropic/claude-haiku-4.5`.

## Pilot

Three questions ran all 16 calls each. 40 of the 48 calls answered within the
three attempts, the rest hit 429 `overloaded` while two other runs shared the
route. Every answer had a valid letter and finish reason `stop`. The pilot cost
$0.12.

## Run

6 December 2026, 13:51 to 16:34 UTC, 16 calls at a time. 6,764 of 6,768 calls
answered with finish reason `stop`. 12 attempts failed with `internal_error`,
all on one question and view (below), and a rerun repeated the failure
three more times per call. The engine reported **$15.98258** for the answered
calls.

| View | Calls | Mean prompt tokens | Mean completion tokens | Reported cost | Median seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| `original` | 1,692 | 638 | 315 | $3.75 | 21.7 |
| `reduced` | 1,692 | 394 | 313 | $3.31 | 21.7 |
| `center` | 1,688 | 829 | 316 | $4.07 | 22.2 |
| `tiles` | 1,692 | 1,220 | 330 | $4.86 | 22.8 |

Unlike Gemini, this model bills fewer prompt tokens for a smaller image, so
`reduced` saves 12% of the cost of `original`.

**One question is left out.** All four samples of `dev_Pharmacy_3` at `center`
failed on every attempt. The view's crop is a 329 × 100 px PNG of a 548 × 166
px image. The same crop fails with the alpha channel flattened onto white,
and the uncropped image answers, so the image size is the likely cause, but
the engine reports only `internal_error`
([ScreamingFace/screamingface#2286](https://github.com/ScreamingFace/screamingface/issues/2286)). The analysis leaves that question
out, so the replay covers 422 questions; the Gemini bank has all 423.

**Two replies carry no letter.** The `original` sample 3 and `reduced` sample 1
of `dev_Sociology_2` end without `ANSWER: X`. They count as wrong answers, as a
missing answer would in a deployment.

The [call table](results/mmmu-dev-claude-haiku-answer-bank-2026-12-06/calls.csv)
has one row per answered call. The full record of every attempt is a
[release asset](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/mmmu-dev-claude-haiku-answer-bank-2026-12-06-calls.jsonl)
(SHA-256 `833f03e07b8482e6450b3f14b25bb04be7ef17ae26c000096cb8a6faaf7a8b22`).

## Results

On 422 questions, with paired 95% bootstrap intervals over questions (10,000
resamples, seed 20261205). Gains are over one original call. The
[summary](results/mmmu-dev-claude-haiku-answer-bank-2026-12-06/summary.json)
holds all 37 policies.

| Policy | Accuracy | Calls | Cost per question | Gain over one original call |
| --- | ---: | ---: | ---: | ---: |
| One original call | 69.61% | 1.00 | $0.00222 | — |
| One `reduced` call | 68.54% | 1.00 | $0.00196 | −1.07 pp (−3.08, +0.95) |
| One `center` call | 70.79% | 1.00 | $0.00241 | +1.18 pp (−0.83, +3.20) |
| One `tiles` call | 68.66% | 1.00 | $0.00287 | −0.95 pp (−3.02, +1.07) |
| Four original calls, vote | 70.62% | 4.00 | $0.00887 | +1.01 pp (−0.12, +2.19) |
| Original until two agree | 70.62% | 2.19 | $0.00494 | +1.01 pp (−0.12, +2.19) |
| One call per view, vote | 70.53% | 4.00 | $0.00946 | +0.92 pp (−0.15, +1.97) |
| Original, then `reduced`, `center`, `tiles` until two agree | 70.54% | 2.21 | $0.00477 | +0.93 pp (−0.33, +2.19) |
| Four `tiles` calls, vote | 69.67% | 4.00 | $0.01149 | +0.06 pp (−2.25, +2.37) |

**The three Gemini findings hold.**

- **No view beats the original.** `center` is 1.2 points above, inside an
  interval of ±2 points; `reduced` and `tiles` are about 1 point below.
- **Views do not beat samples.** One call per view scores 0.09 points below
  four original calls (−1.53 to +1.33) and costs 7% more. Escalating through the
  views scores 0.07 points below escalating through original samples (−1.64
  to +1.48).
- **Two agreeing answers are enough.** The original until two agree matches the
  four-call vote at 56% of its cost, against 52% on Gemini.

**The model is 16 points weaker, and its vote gains the same.** One original
call scores 69.6% against Gemini's 86.1%, and four calls add 1.0 point against
Gemini's 0.9. The ceiling at least one of the four original samples is correct
is 80.09%, and over all 16 calls 88.63%.

| Questions | Count | One original call | Original until agreement | One `center` call | One call per view, vote |
| --- | ---: | ---: | ---: | ---: | ---: |
| One image | 402 | 70.0% | 70.9% | 71.0% | 70.9% |
| Several images | 20 | 62.5% | 65.0% | 67.5% | 63.5% |
| Source within 1,024 px | 331 | 69.3% | 70.2% | 70.5% | 70.0% |
| Source larger than 1,024 px | 91 | 70.6% | 72.0% | 71.7% | 72.6% |

Unlike Gemini, this model does not do worse on the shrunk questions. With 20
multi-image questions the group differences are noise.

These results are on development questions and select no policy for the
held-out questions.

## Reproduce

```bash
uv run --locked python -u -m scripts.run_answer_bank run experiments/mmmu-dev-claude-haiku-answer-bank-2026-12-06.toml OUTPUT_DIR
uv run --locked python -m scripts.analyze_answer_bank experiments/mmmu-dev-claude-haiku-answer-bank-2026-12-06.toml OUTPUT_DIR/calls.csv OUTPUT_DIR/summary.json
```

A rerun into the same directory resumes the missing calls. The runner needs
the Cloudflare Access sign-in of the grant account. Source revision
`a40568f`.
