# Frozen protocol for the held-out comparison

[Policies and primary comparisons](mmmu-heldout-comparison-2026-12-07.toml) ·
[Scoring script](../scripts/analyze_held_out.py) ·
Banks: [Gemini](mmmu-heldout-gemini-flash-answer-bank-2026-12-07.toml),
[Haiku](mmmu-heldout-claude-haiku-answer-bank-2026-12-07.toml),
[Qwen](mmmu-heldout-qwen4-max-answer-bank-2026-12-07.toml) ·
[Split](mmmu-validation-dev-holdout-split-2026-12-04.md) ·
[Development findings](../docs/findings-development-2026-12-06.md)

**Status.** Written on 2026-12-07, before any held-out call of these policies.
The protocol is frozen by the commit that adds this file. OpenMined agreed the same day
to the split, which moved a third of MMMU validation into development. The run
finished on 2026-12-16; see [Results](#results).

**Question.** On questions that played no part in choosing the policies, does
spending calls on image views beat spending them on repeated answers to the
unchanged image, and does a vote across model families help?

## What is fixed

- **Questions.** The 565 held-out questions of the split, from `MMMU/MMMU`
  validation at `171b0ef74cd1704464e6940860968009d8cdd59a`, which also supplies
  the gold letters.
- **Models.** Gemini 3 Flash Preview (G), Claude Haiku 4.5 (H) and Qwen4 Max
  (Q), through the same route as their development banks.
- **Calls.** Four views (`original`, `reduced` to 512 px, `center` crop, two end
  `tiles`), four samples of each: 9,040 calls a model, 27,120 in all.
- **Settings.** The development prompt, web search off, no cache, temperature
  0.7. Output is capped at 4,096 tokens for G and H and 8,192 for Q. H accepts
  no seed.

## The five methods

| Method of the proposal | Frozen policy |
| --- | --- |
| Single pass | One call on the original |
| Same-image resampling | Four calls on the original, majority vote |
| Fixed-view TTA | One call on each of the four views, majority vote |
| Disagreement-triggered TTA | `original`, `reduced`, `center`, `tiles` in that order until two answers agree |
| Cross-model ensemble | One call each to Q, G and H, majority vote |

Two controls and one candidate complete the set: same-image calls until two
answers agree, three calls to Q alone, and Q and G alternately until two answers
agree. Every vote tie goes to the earliest call.

## Primary comparisons

Eleven comparisons form the confirmatory family. "Detectable" is the smallest
true difference that 565 questions would find with 80% power at the strictest
Holm step (two-sided 0.05 / 11), estimated from the spread of the development
differences.

| Comparison | Families | On development, points | Detectable, points |
| --- | --- | --- | --- |
| Fixed views over same-image vote | G, H, Q | G −0.30, H −0.09, Q not run | G 1.6, H 2.3 |
| Triggered views over same-image stopping | G, H, Q | G −0.35, H −0.07, Q not run | G 1.8, H 2.6 |
| Same-image stopping over one call | G, H, Q | G +0.89, H +1.00, Q +0.12 | G 1.1, H 1.9, Q 0.8 |
| One call per family over three Q calls | all | −1.07 | 2.0 |
| Q and G alternately over Q alone | Q, G | +0.77 | 1.3 |

**The held-out set can confirm only differences of about 1 to 2.5 points.** The
gains seen on development are mostly smaller, so several of them are likely to
come out as not significant even if real. A comparison that is not significant
is reported with its interval as "no difference detected", never as "no
difference".

Accuracy, calls and cost of every policy are reported alongside. All other
comparisons and breakdowns are exploratory and will be labeled so.

## Scoring rules

- **Answer.** The last `ANSWER: X` of a reply. A reply without one is an answer
  with no letter, which no vote counts.
- **Replay.** A policy is evaluated over every combination of the four recorded
  samples it could have drawn, and averaged, as on development.
- **Failures.** A call gets three attempts in a run, and the run is repeated
  into the same directory up to three more times. A call still unanswered counts
  as an answer with no letter. Scoring stops with an error if any model and view
  lacks more than 1% of its calls.
- **Sensitivity.** Every primary comparison is repeated on the questions that
  have all their calls answered.
- **Test.** Per question, the difference in replayed accuracy between the two
  policies. Two-sided paired sign-flip permutation test (100,000 flips), Holm
  adjustment over the eleven, significance at 0.05. Paired 95% bootstrap
  intervals (10,000 resamples), unadjusted. Seeds are 20261205.

## What is already known about these questions

The hosted Gemini baselines ran on all 847 validation questions before the
split, so their held-out totals are known: 83.19% for one call and 86.02% for
the four-call vote. Their per-question outcomes balanced the split. No view,
Haiku, Qwen or ensemble policy has run on a held-out question, and no policy was
chosen from held-out results.

## Known risks

- The `tiles` request for `validation_Geography_16` is 8.4 MB. The route accepted
  6.3 MB and rejected 11 MB in earlier runs, so this call may fail; it then
  counts as unanswered.
- The route closes calls after about 92 seconds
  ([ScreamingFace/screamingface#2304](https://github.com/ScreamingFace/screamingface/issues/2304)),
  which cuts Q's longest reasoning most.
- The Gemini model is a preview name and may change under it. All three banks
  should run on the same day.

## Cost and time

| Model | `original` | `reduced` | `center` | `tiles` | Total | Budget cap |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| G | $3.46 | $3.43 | $4.77 | $5.95 | $17.61 | $27 |
| H | $5.12 | $4.50 | $5.57 | $6.61 | $21.80 | $33 |
| Q | $6.02 | $5.7–6.0 | $6.3–6.8 | $6.8–7.6 | $25–27 | $40 |

**About $65 in all.** G and H are the mean reported cost per call on the 282
validation development questions, times 2,260 calls a view. Q's views were never
run: its range scales its measured input price by how G's and H's prompt tokens
grow with each view. Failed attempts report no cost.

At 8 calls at a time and the median development latency, the banks take about
3.5 hours (G), 7 hours (H) and 6.5 hours (Q), so about 7 hours side by side,
plus reruns.

## Run

```bash
uv run --locked python -u -m scripts.run_answer_bank run experiments/mmmu-heldout-gemini-flash-answer-bank-2026-12-07.toml experiments/results/mmmu-heldout-gemini-flash-answer-bank-2026-12-07
```

The Haiku and Qwen banks run the same way from their configurations. Then:

```bash
uv run --locked python -m scripts.analyze_held_out experiments/mmmu-heldout-comparison-2026-12-07.toml experiments/results/mmmu-heldout-comparison-2026-12-07/summary.json
```

## Deviations

None. Each bank used the first run and all three reruns, 20 minutes apart.

## Results

Run on 2026-12-16 from commit `89b13fa` with ScreamingFace SDK 0.1.19, the three
banks side by side.
[Scores](results/mmmu-heldout-comparison-2026-12-07/summary.json).

**No primary comparison passes the Holm adjustment.** Image views showed no
detectable difference from repeated answers to the unchanged image, in any of
the three families.

| Accuracy, % | Calls | Gemini | Haiku | Qwen |
| --- | --- | ---: | ---: | ---: |
| Single pass | 1 | 84.38 | 71.11 | 87.57 |
| Same-image resampling, vote | 4 | 84.87 | 71.28 | 87.96 |
| Fixed-view TTA, vote | 4 | 84.52 | 72.12 | 87.29 |
| Same-image stopping | about 2.1 | 84.87 | 71.28 | 87.96 |
| Disagreement-triggered TTA | about 2.1 | 84.44 | 71.83 | 87.11 |

The cross-model ensemble, one call to each family, scores 86.95% at three calls;
three calls to Qwen alone score 87.96%. Qwen and Gemini alternately until two
agree score 88.07%.

| Primary comparison | Family | Difference, points | 95% interval | Holm p |
| --- | --- | ---: | --- | ---: |
| Fixed views over same-image vote | Gemini | -0.35 | -1.26 to +0.58 | 1.00 |
| Fixed views over same-image vote | Haiku | +0.84 | -0.40 to +2.09 | 1.00 |
| Fixed views over same-image vote | Qwen | -0.67 | -1.47 to +0.06 | 0.79 |
| Triggered views over same-image stopping | Gemini | -0.43 | -1.48 to +0.62 | 1.00 |
| Triggered views over same-image stopping | Haiku | +0.54 | -0.90 to +1.97 | 1.00 |
| Triggered views over same-image stopping | Qwen | -0.86 | -1.72 to -0.05 | 0.48 |
| Same-image stopping over one call | Gemini | +0.49 | -0.04 to +1.06 | 0.95 |
| Same-image stopping over one call | Haiku | +0.18 | -0.80 to +1.15 | 1.00 |
| Same-image stopping over one call | Qwen | +0.40 | -0.13 to +0.93 | 1.00 |
| One call per family over three Qwen calls | all | -1.02 | -2.15 to +0.13 | 0.78 |
| Qwen and Gemini over Qwen alone | Qwen, Gemini | +0.11 | -0.60 to +0.80 | 1.00 |

The intervals exclude view gains larger than about 0.6 points for Gemini, 0.1
for Qwen and 2.1 for Haiku over the same-image vote. The gain of same-image
stopping over one call seen on development (+0.89, +1.00, +0.12) is not
confirmed.

**Completeness.** Each bank answered 9,036 of 9,040 calls. The four missing calls
of each are the `tiles` view of `validation_Geography_16`, rejected as too large,
the risk listed above. On the other 564 questions the conclusions are the same.
Haiku gave 11 replies without a letter; one Qwen reply hit the token limit.

**Cost.** $17.44 for Gemini, $21.48 for Haiku and $26.67 for Qwen, $65.59 in all,
as reported for answered calls. The first pass took 5.3, 5.2 and 6.4 hours.

**Against the hosted Gemini baseline.** One seeded call scores 84.39% here and
84.69% in the hosted four-call run, on average over four seeds. The four-call
votes differ more, 84.87% against 86.02%: they disagree on 26 questions, 17 to 9,
which a sign test does not tell apart from chance.

Every attempt, with replies:
[Gemini](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/mmmu-heldout-gemini-flash-answer-bank-2026-12-07-calls.jsonl)
(SHA-256 `712b77b845e5f57b4b1ae698b13e828ae1ff6779a3a1cf5a844eaf1089e3b949`),
[Haiku](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/mmmu-heldout-claude-haiku-answer-bank-2026-12-07-calls.jsonl)
(SHA-256 `19132996e1b873d9ab3a4568c74f7284f9500f255fb14965ea61d9661be12326`),
[Qwen](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/mmmu-heldout-qwen4-max-answer-bank-2026-12-07-calls.jsonl)
(SHA-256 `7daf3ddf36c39acf2d388a6d6916c4540822708d93409fbafed345489b5bded9`).
