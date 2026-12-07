# Voting across two model families

[Configuration](mmmu-dev-cross-model-vote-2026-12-07.toml) ·
[Script](../scripts/analyze_cross_model.py) ·
[Gemini bank](mmmu-dev-gemini-flash-answer-bank-2026-12-05.md) ·
[Haiku bank](mmmu-dev-claude-haiku-answer-bank-2026-12-06.md) ·
[Summary](results/mmmu-dev-cross-model-vote-2026-12-07/summary.json)

The [proposal](../docs/research.md#compare-five-ways-to-produce-an-answer)
compares visual diversity with model diversity. This replay builds the
cross-model ensemble from answers already recorded, so it makes no call and
costs nothing.

**Hypothesis.** Adding calls to a second model family raises accuracy over the
same number of calls to Gemini alone.

## Method

Both banks hold four original-view answers to each of the 423 development
questions, from Gemini 3 Flash Preview (G) and Claude Haiku 4.5 (H). A policy
is the list of models to call, such as `GGH`. Every combination of recorded
samples it could have drawn, without replacement within a model, is scored and
averaged. A vote tie goes to the earliest call, so Gemini goes first. Each
policy is compared with Gemini alone with the same number of calls and the same
stopping rule, by paired 95% bootstrap intervals over questions (10,000
resamples, seed 20261205).

## Results

| Policy | Accuracy | Calls | Cost per question | Gain over Gemini alone (95% CI) |
| --- | ---: | ---: | ---: | ---: |
| `G` | 86.05% | 1.00 | $0.00149 | — |
| `H` | 69.68% | 1.00 | $0.00221 | −16.37 pp (−20.04, −12.83) |
| `GH` | 86.05% | 2.00 | $0.00371 | +0.00 pp |
| `GGH` | 86.22% | 3.00 | $0.00520 | −0.48 pp (−1.22, +0.23) |
| `GGGH` | 86.74% | 4.00 | $0.00669 | −0.20 pp (−0.64, +0.21) |
| `GGHH` | 86.11% | 4.00 | $0.00741 | −0.82 pp (−1.77, +0.07) |
| `GHHH` | 76.24% | 4.00 | $0.00814 | −10.70 pp (−14.16, −7.34) |
| `GGGG` (Gemini alone) | 86.94% | 4.00 | $0.00597 | — |
| Until two agree, `GGGG` | 86.94% | 2.07 | $0.00313 | — |
| Until two agree, `GGHG` | 86.59% | 2.08 | $0.00318 | −0.34 pp (−1.08, +0.34) |
| Until two agree, `GHGH` | 86.11% | 2.28 | $0.00421 | −0.82 pp (−1.77, +0.07) |

**The hypothesis fails for this pair.** No mix beats Gemini alone with the same
number of calls. Every added Haiku call costs 1.5 times a Gemini call and takes
a vote from the stronger model. With one call each, a disagreement is a tie
that goes to Gemini, so `GH` is `G` at 2.5 times the cost.

**Disagreement marks harder questions, and Gemini stays the better bet.** One sample
of each model agrees 74% of the time, and the agreed letter is correct 90% of
the time. When they differ, Gemini is still right 75% of the time and Haiku
12%. A disagreement is a reason to spend more on the question; switching to Haiku's
answer would lose more often than it wins.

**The models do cover each other a little.** At least one of the eight recorded
samples is correct on 92.43% of questions, against 89.60% for Gemini's four.
The 2.8 points are the most a perfect chooser could add; voting adds none of
them.

## Limits

- **Two models cannot form a conventional majority.** With two members of
  unequal strength, the weaker one never outvotes the stronger one with one
  call each. The proposal's cross-model ensemble needs at least a third model,
  and ideally members closer in accuracy.
- **The pair is lopsided.** Haiku scores 16 points below Gemini and costs more
  per call, so this result says nothing about ensembles of comparably strong
  models.
- Results are on development questions and select no policy for the held-out
  questions.

## Reproduce

```bash
uv run --locked python -m scripts.analyze_cross_model experiments/mmmu-dev-cross-model-vote-2026-12-07.toml OUTPUT_DIR/summary.json
```

The replay reads the two banks' committed call tables and the MMMU gold
letters. It needs no sign-in.
