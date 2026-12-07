# Voting across three model families

[Configuration](mmmu-dev-three-model-vote-2026-12-07.toml) ·
[Script](../scripts/analyze_cross_model.py) ·
[Qwen bank](mmmu-dev-qwen4-max-answer-bank-2026-12-07.md) ·
[Gemini bank](mmmu-dev-gemini-flash-answer-bank-2026-12-05.md) ·
[Haiku bank](mmmu-dev-claude-haiku-answer-bank-2026-12-06.md) ·
[Summary](results/mmmu-dev-three-model-vote-2026-12-07/summary.json)

The [two-model vote](mmmu-dev-cross-model-vote-2026-12-07.md) could not test the
proposal's [cross-model ensemble](../docs/research.md#compare-five-ways-to-produce-an-answer):
two models cannot form a majority, and Haiku is far weaker than Gemini. With
Qwen4 Max there are three members, two of them about equally accurate. The
replay makes no call and costs nothing.

**Hypothesis.** One call to each of the three families beats three calls to the
best single family.

## Method

Each bank holds four original-view answers to each of the 423 development
questions, from Qwen4 Max (Q), Gemini 3 Flash Preview (G) and Claude Haiku 4.5
(H). A policy is the list of models to call. Every combination of recorded
samples it could have drawn, without replacement within a model, is scored and
averaged. A vote tie goes to the earliest call. Each policy is compared with Q
alone and with G alone, with the same number of calls and the same stopping
rule, by paired 95% bootstrap intervals over questions (10,000 resamples, seed
20261205).

## Results

One call each scores 87.83% (Q), 86.05% (G) and 69.68% (H).

| Policy | Accuracy | Calls | Cost per question | Over Q alone (95% CI), pp | Over G alone (95% CI), pp |
| --- | ---: | ---: | ---: | ---: | ---: |
| `QQQ` | 88.06% | 3.00 | $0.00817 | — | +1.36 (−0.95, +3.70) |
| `QGH` | 86.99% | 3.00 | $0.00643 | −1.07 (−2.32, +0.17) | +0.28 (−1.42, +2.06) |
| `QQG` | 88.48% | 3.00 | $0.00694 | +0.41 (−0.12, +1.00) | +1.77 (−0.22, +3.90) |
| `QGG` | 87.88% | 3.00 | $0.00571 | −0.18 (−1.95, +1.60) | +1.18 (+0.27, +2.19) |
| `QQQQ` | 87.94% | 4.00 | $0.01089 | — | +1.00 (−1.36, +3.37) |
| `QQGG` | 88.71% | 4.00 | $0.00843 | +0.77 (+0.03, +1.60) | +1.77 (−0.20, +3.85) |
| `GGQQ` | 87.84% | 4.00 | $0.00843 | −0.10 (−1.93, +1.73) | +0.91 (−0.08, +1.91) |
| `QGHQ` | 88.21% | 4.00 | $0.00915 | +0.27 (−0.40, +0.96) | +1.27 (−0.74, +3.41) |
| Until two agree, `QQQQ` | 87.94% | 2.05 | $0.00591 | — | +1.00 (−1.36, +3.37) |
| Until two agree, `GGGG` | 86.94% | 2.07 | $0.00313 | −1.00 (−3.37, +1.36) | — |
| Until two agree, `QGQG` | 88.71% | 2.11 | $0.00498 | +0.77 (+0.03, +1.60) | +1.77 (−0.20, +3.85) |
| Until two agree, `GQGQ` | 87.84% | 2.11 | $0.00453 | −0.10 (−1.93, +1.73) | +0.91 (−0.08, +1.91) |
| Until two agree, `GQHG` | 87.12% | 2.13 | $0.00449 | −0.82 (−2.60, +0.91) | +0.18 (−1.08, +1.51) |

**The hypothesis fails.** One call per family (`QGH`) scores 1.1 points below
three Qwen calls. Its third member is 16 to 18 points weaker than the other two,
and where Q and G differ it takes part in the decision.

**The two strong families together do best.** Calling Q and G alternately until
two answers agree (`QGQG`) scores 88.71%, the highest accuracy in the table, with
2.11 calls and 46% of the cost of four Qwen calls.

**That lead is small and partly chosen.** It is 0.77 points over Qwen alone, with
an interval that starts at +0.03, among 24 unadjusted policies. It also depends
on who wins ties: with Gemini first (`GQGQ`) the same calls score 87.84%. Qwen
was put first because it is the more accurate model on these same questions.
Treat `QGQG` as a candidate to freeze for the held-out questions, and its margin
as unconfirmed.

**Agreement across families is a usable signal.** One sample each of Q and G
agrees on 90.2% of questions, and the agreed letter is right 92.1% of the time.
When they differ, Q is right 48%, G 30%, and neither 21%.

**Most of the headroom stays out of reach.** At least one of the twelve recorded
samples is correct on 94.33% of questions, against 90.31% for Qwen's four. The
best replayed vote scores 88.71%, 5.6 points below that ceiling.

## Limits

- **Development questions only.** Policy order, including which model breaks
  ties, was compared on the questions that report the result.
- **Samples are not equally conditioned.** Qwen's bank records only replies that
  finished within about 92 seconds, and Haiku's samples have no seed.
- **One benchmark**, multiple choice.

## Reproduce

```bash
uv run --locked python -m scripts.analyze_cross_model experiments/mmmu-dev-three-model-vote-2026-12-07.toml OUTPUT_DIR/summary.json
```

The replay reads the three banks' committed call tables and the MMMU gold
letters. It needs no sign-in.
