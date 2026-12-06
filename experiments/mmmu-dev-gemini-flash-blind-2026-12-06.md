# What the image contributes, and why the model still fails

[Configuration](mmmu-dev-gemini-flash-blind-2026-12-06.toml) ·
[Script](../scripts/run_answer_bank.py) ·
[Answer bank](mmmu-dev-gemini-flash-answer-bank-2026-12-05.md) ·
[Blind results](results/mmmu-dev-gemini-flash-blind-2026-12-06/) ·
[Error review](results/mmmu-dev-gemini-flash-error-review-2026-12-06/classification.json)

Every view of the answer bank failed to beat the original image. Two
explanations remain: the model already sees what it needs and fails elsewhere,
or the benchmark rarely depends on the image. This experiment measures the
second directly and reviews the questions the model gets wrong in every
sample, to see what kind of error they are.

**Hypotheses.** The image carries most of the accuracy, so MMMU does depend on
it; and the errors that sampling and views cannot fix are mostly not
perception errors.

## Blind run

The same 423 development questions, four samples each, with the image
withheld. The instruction tells the model that the image is unavailable and
asks for the most likely option. Everything else matches the bank: Gemini 3
Flash Preview, web search off, temperature 0.7, seeds 0 to 3, no cache.

The run took place on 6 December 2026, 18:30 to 19:07 UTC. All 1,692 calls
answered with finish reason `stop`, with no failed attempt, at $1.34 (185
prompt tokens and 233 completion tokens per call on average). The
[call table](results/mmmu-dev-gemini-flash-blind-2026-12-06/calls.csv) has one
row per call. The full record is a
[release asset](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/mmmu-dev-gemini-flash-blind-2026-12-06-calls.jsonl)
(SHA-256 `31c3b82bb04e12441a7d0e7b079628b3811bd530e3b2e2c6eaf96d2d2d5a41cb`).

| Policy | Accuracy | Gain over one original call (95% CI) |
| --- | ---: | ---: |
| One original call | 86.05% | — |
| One blind call | 60.99% | −25.06 pp (−29.20, −21.10) |
| Four blind calls, vote | 61.11% | −24.94 pp |
| One original and one blind call, vote (a tie goes to the original) | 86.05% | +0.00 pp |

**Without the image the model answers 61% of the questions correctly; the
image adds 25 points.** A guess among four options would score 25%, so the text alone carries a large
share of the answers. Four blind samples agree
so closely that voting adds 0.1 point.

Splitting the questions by whether the original and the blind answers are right
(a question counts as right when at least half its samples are):

| | Blind right | Blind wrong |
| --- | ---: | ---: |
| **Original right** | 260 | 112 |
| **Original wrong** | 9 | 42 |

On 112 questions (26%) the image decides the answer, and on 9 the image misleads
the model. On 42 the model is wrong in both settings.

## Review of the unanimous errors

32 of the 423 questions got the same wrong letter in all four original samples.
Four reviewers, each a Claude agent working through eight of the questions,
opened the image, read the question and one reply, and worked out the answer.
Each assigned a main cause and judged whether a zoom or a higher resolution
would plausibly have fixed the error.

| Main cause | Questions |
| --- | ---: |
| The key or the question is faulty or debatable | 18 |
| Missing or misapplied subject knowledge | 8 |
| Faulty reasoning from correct facts | 3 |
| Perception of the image | 3 |

A zoom would help on none of them by the reviewers' judgment, and five were
marked unclear. The three perception cases are one skin-disease image with a
third pathogen missed and two medical images (an ECG and a histology field)
where the model's reading of fine structure is uncertain. A spot check of three
claimed key faults confirms them: in `validation_Electronics_13` two options
have the same text, and in `dev_Accounting_3` the key violates the identity
that cash flow from assets equals the flows to creditors and stockholders.

Without the image the model answers these 32 questions correctly in 10% of its
samples, against none with it, so on a few of them the image misleads.

## What this shows

The data fits the reading that the model perceives the images well enough for
this benchmark and fails on knowledge and reasoning, and on questions whose key
is itself in doubt. Three limits apply:

- **The reviewers are not independent.** They are the same kind of model as
  the one under review, they saw the key, and no human checked them, so "the
  key is faulty" is a reviewer's judgment. A human review of the 18 would
  turn it into a count of known key errors.
- **Unanimous errors over-represent faulty items.** A question with a wrong key
  is wrong in every sample, so these 32 are not a sample of all errors. The
  other errors are the ones sampling and views can move, and they were not
  reviewed.
- **MMMU rarely needs fine detail.** The image decides about a quarter of the
  answers, and for them the model reads it at the resolution the benchmark
  provides. The results say nothing about benchmarks where small regions or
  dense text decide the answer.

## Reproduce

```bash
uv run --locked python -u -m scripts.run_answer_bank run experiments/mmmu-dev-gemini-flash-blind-2026-12-06.toml OUTPUT_DIR
uv run --locked python -m scripts.analyze_answer_bank experiments/mmmu-dev-gemini-flash-blind-2026-12-06.toml OUTPUT_DIR/calls.csv OUTPUT_DIR/summary.json \
  --extra-table experiments/results/mmmu-dev-gemini-flash-answer-bank-2026-12-05/calls.csv \
  --views original,blind
```

The error review has no script: its 32 classifications are in
`classification.json`, with the question ID, cause, zoom judgment and one line
of evidence each. Source revision `a40568f` plus the `blind` view added in
the commit that records this experiment.
