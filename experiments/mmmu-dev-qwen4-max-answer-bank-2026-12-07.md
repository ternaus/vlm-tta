# Answer bank on a third model family: four original samples

[Configuration](mmmu-dev-qwen4-max-answer-bank-2026-12-07.toml) ·
[Script](../scripts/run_answer_bank.py) ·
[Pilot that chose the model](mmmu-dev-third-model-pilot-2026-12-07.md) ·
[Gemini answer bank](mmmu-dev-gemini-flash-answer-bank-2026-12-05.md) ·
[Results](results/mmmu-dev-qwen4-max-answer-bank-2026-12-07/)

The cross-model ensemble of the proposal needs members of similar accuracy. This
experiment records Qwen4 Max on every development question, so that the ensemble
can be replayed against the Gemini and Haiku banks.

**Hypothesis.** Qwen4 Max is about as accurate as Gemini on all 423 questions,
as it was on the pilot's 100, and stopping at two agreeing answers matches four
calls at about half the cost, as on the other two families.

## What differs from the Gemini bank

The questions, pinned revisions, sorted-ID hash, prompt, answer pattern, web
search off, temperature 0.7, seeds and no cache are the bank's. Three things
differ:

- **Original view only**, four samples per question. No view beat the original
  on the other two families, and the ensemble replay needs original answers.
- **8,192 output tokens**, as in the pilot, against 4,096. The longest reply
  used 7,335.
- **Model text** `/openrouter/qwen/qwen4-max`, 8 calls at a time.

## Run

7 December 2026, 16:54 to 18:49 UTC, including two reruns that filled gaps.
All 1,692 calls answered with finish reason `stop` and an answer letter. The
engine reported **$4.60823** for them, with a mean of 534 prompt and 538
completion tokens and a median of 20.2 seconds a call.

1,778 attempts were made. 61, on 40 questions, were cut off after about 92
seconds ([ScreamingFace/screamingface#2304](https://github.com/ScreamingFace/screamingface/issues/2304)).
25 failed with `internal_error`, 15 of them on `dev_Architecture_and_Engineering_3`.

The [call table](results/mmmu-dev-qwen4-max-answer-bank-2026-12-07/calls.csv)
has one row per answered call. The full record of every attempt is a
[release asset](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/mmmu-dev-qwen4-max-answer-bank-2026-12-07-calls.jsonl)
(SHA-256 `57c3dc3d204934d9343c849c7866e3e96b721e73a8e068b5945279d2ff653f60`).

## Results

On 423 questions, with paired 95% bootstrap intervals over questions (10,000
resamples, seed 20261205). Gains are over one call. The
[summary](results/mmmu-dev-qwen4-max-answer-bank-2026-12-07/summary.json) holds
every policy.

| Policy | Accuracy | Calls | Cost per question | Gain over one call |
| --- | ---: | ---: | ---: | ---: |
| One call | 87.83% | 1.00 | $0.00272 | — |
| Three calls, vote | 88.06% | 3.00 | $0.00817 | +0.24 pp (−0.22, +0.69) |
| Four calls, vote | 87.94% | 4.00 | $0.01089 | +0.12 pp (−0.35, +0.59) |
| Until two agree | 87.94% | 2.05 | $0.00591 | +0.12 pp (−0.35, +0.59) |

- **As accurate as Gemini.** One call scores 87.83% against Gemini's 86.05% on
  the same questions, at 1.8 times the price.
- **Voting gains almost nothing.** The four samples agree on 92.4% of questions,
  and four calls add 0.1 points, against 0.9 on Gemini and 1.0 on Haiku. At
  least one of the four samples is correct on 90.31%, so a perfect chooser could
  add 2.5 points.
- **Two agreeing answers are still enough.** Stopping there matches four calls
  at 54% of the cost.

| Questions | Count | One call | Until two agree |
| --- | ---: | ---: | ---: |
| One image | 403 | 88.2% | 88.3% |
| Several images | 20 | 80.0% | 80.0% |
| Source within 1,024 px | 332 | 90.0% | 89.8% |
| Source larger than 1,024 px | 91 | 79.9% | 81.3% |

## Limits

- **The time limit shapes the samples.** A retry repeats the seed, and only a
  reply that finishes within about 92 seconds is recorded. The bank therefore
  under-represents the model's longest reasoning, by an unknown amount.
- Results are on development questions and select no policy for the held-out
  questions.

## Reproduce

```bash
uv run --locked python -u -m scripts.run_answer_bank run experiments/mmmu-dev-qwen4-max-answer-bank-2026-12-07.toml OUTPUT_DIR
```

```bash
uv run --locked python -m scripts.analyze_answer_bank experiments/mmmu-dev-qwen4-max-answer-bank-2026-12-07.toml OUTPUT_DIR/calls.csv OUTPUT_DIR/summary.json
```

A rerun into the same directory resumes the missing calls. The runner needs the
Cloudflare Access sign-in of the grant account. Recorded at source revision
`5cb5111`.
