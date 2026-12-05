# Same-image voting at smaller and adaptive budgets

[Configuration](mmmu-validation-dev-vote-budget-2026-12-05.toml) ·
[Script](../scripts/analyze_vote_budget.py) ·
[Per-call table](results/mmmu-validation-dev-vote-budget-2026-12-05/calls.csv) ·
[Summary](results/mmmu-validation-dev-vote-budget-2026-12-05/summary.json) ·
[Recorded vote](mmmu-validation-gemini-flash-same-image-vote-2026-11-17-gcp.md) ·
[Split](mmmu-validation-dev-holdout-split-2026-12-04.md)

The published four-call vote made 3,388 independent calls, four per question,
with the same image and prompt. Any subset or ordering of a question's four
answers is what a smaller or sequential policy would have returned, at the
recorded cost of the calls it uses. This analysis replays those answers on the
282 development questions of the validation split. It made no model calls and
cost nothing.

Questions:

- How much does each added same-image call buy?
- Can an adaptive policy keep the four-call accuracy at a lower cost?
- How much of the published gain over the single pass comes from voting?

## Method

- **Input.** For each call, the [per-call table](results/mmmu-validation-dev-vote-budget-2026-12-05/calls.csv) holds the extracted letter, reported cost, tokens and provider latency for all 847 questions. The `extract` command builds it from the [hosted report](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/mmmu-validation-gemini-flash-same-image-vote-2026-11-17-gcp-after-update-report.json) (SHA-256 `ff1dd82fb08dc69b3ffae9a0ec61e38ddb55eb578be5f88dae8ebee3df1c78e7`). It fails unless every extracted letter matches the published answer table. Only development questions enter the analysis.
- **Gold answers.** `MMMU/MMMU` revision `171b0ef74cd1704464e6940860968009d8cdd59a`, the dataset behind hosted revision `5b008891134ef4c1`. They agree with the vote's answer on all 730 questions the hosted grader marked correct.
- **Vote.** The most frequent valid letter. A tie goes to the earliest answer among the leaders. This rule reproduces the hosted vote on all 847 questions, including the 29 ties.
- **Fixed budgets.** A vote of k calls is averaged over every ordered choice of k of the four recorded calls, so ties are broken in every possible order.
- **Adaptive policies.** Each is averaged over all 24 orders of the four calls.
  - *Stop at first agreement*: call until one letter has two votes, up to four calls.
  - *Stop if first two agree*: make two calls; if they disagree, make the other two and vote over four.
- **Uncertainty.** Paired 95% bootstrap intervals for the gain over one call, resampling questions (10,000 resamples, seed 20261205).

All calls used temperature 0.7 and at most 4,096 output tokens. Every call finished normally and returned a valid letter.

## Results

| Policy | Accuracy | Calls per question | Cost per question | Gain over one call (95% CI) |
| --- | ---: | ---: | ---: | ---: |
| One call | 85.73% | 1.00 | $0.00153 | — |
| Vote of 2 | 85.73% | 2.00 | $0.00306 | +0.00 pp |
| Vote of 3 | 86.44% | 3.00 | $0.00460 | +0.71 pp (−0.03, +1.45) |
| Vote of 4 | 86.61% | 4.00 | $0.00613 | +0.89 pp (+0.09, +1.77) |
| Stop at first agreement | 86.61% | 2.08 | $0.00320 | +0.89 pp (+0.09, +1.77) |
| Stop if first two agree | 86.61% | 2.14 | $0.00332 | +0.89 pp (+0.09, +1.77) |

**Stopping at the first agreement keeps the four-call accuracy at 52% of its
cost.** On 250 of 282 questions all four answers agree, so most questions stop
after two calls.

**A vote of two equals one call.** When two answers disagree, the earlier one
wins, which is one call's answer at twice the cost.

**Voting cannot fix what every sample gets wrong.** At least one of the four
calls was correct on 89.72% of questions. That is the ceiling for any vote over
these samples. On 22 questions (7.8%), all four answers agree on a wrong letter.

| Four-call vote shape | Correct | Wrong |
| --- | ---: | ---: |
| 4 | 228 | 22 |
| 3-1 | 12 | 7 |
| 2-2 | 1 | 7 |
| 2-1-1 | 2 | 2 |
| 1-1-1-1 | 1 | 0 |

**Most of the published single-pass gap comes from the output cap, not from
voting.** On these questions, the published single pass reached 84.40% (238
of 282). It used temperature 0 and stopped six answers at 1,024 tokens. With those six
retried at 4,096 tokens, the [combined result](mmmu-validation-gemini-flash-combined-2026-11-15.md)
reaches 85.82% (242), level with one call at temperature 0.7 and 4,096
tokens. Against that, voting adds 0.9 points. The published four-call
comparison changed the temperature, the output cap and the number of calls at
once, so its gain of 2.6 points over the single pass cannot be attributed to
voting alone.

## Implications

- Compare TTA policies against one call with the same generation settings, not
  against the published single pass.
- Same-image voting leaves the 22 unanimous wrong answers and about one point
  of headroom. Different views are the remaining lever for those questions.
- Agreement is a cheap stopping signal. The disagreement-triggered TTA policy
  can use it in the same way.

## Reproduce

Download the hosted report from the release, then:

```bash
uv run --locked python -m scripts.analyze_vote_budget extract REPORT_JSON experiments/results/mmmu-validation-gemini-flash-same-image-vote-2026-11-17-gcp-after-update/answers.csv experiments/results/mmmu-validation-dev-vote-budget-2026-12-05/calls.csv
uv run --locked python -m scripts.analyze_vote_budget analyze experiments/mmmu-validation-dev-vote-budget-2026-12-05.toml experiments/results/mmmu-validation-dev-vote-budget-2026-12-05/summary.json
```

The `analyze` command downloads the pinned MMMU validation shards into
`~/.cache/vlm-tta/mmmu` for the gold answers. Source base
`84f07e28921fba8d886d45cf0b7ebbe908537ad6`.
