# Tiles cut from the full-resolution source image

[Configuration](mmmu-dev-gemini-flash-source-tiles-2026-12-06.toml) ·
[Script](../scripts/run_answer_bank.py) ·
[Views](../scripts/views.py) ·
[Answer bank](mmmu-dev-gemini-flash-answer-bank-2026-12-05.md) ·
[Results](results/mmmu-dev-gemini-flash-source-tiles-2026-12-06/)

The [answer bank](mmmu-dev-gemini-flash-answer-bank-2026-12-05.md) cut its
tiles from the benchmark's copy of each image, which is shrunk to 1,024 px. A
tile of that copy magnifies pixels that are already lost, and the 91
questions whose source is larger score 11 points below the rest. This
experiment asks whether tiles cut from the full-resolution source, which add
information the model has not seen, help on those questions.

**Hypothesis.** Source tiles beat the 1,024 px tiles and the original view on
the questions whose image the benchmark shrank.

## Questions and views

The 91 development questions of the bank with any image larger than 1,024 px
(35 from MMMU `dev`, 56 from the development part of validation, 89 with one
image). The run fails unless their sorted IDs hash to the configured SHA-256.
Source images are the dataset's bytes at the same pinned revisions as the bank.

| View | Images sent |
| --- | --- |
| `source_whole` | The source images, each fitted within 3,072 px (the largest is 2,930 px, so none is resized), instead of the benchmark copies. |
| `source_tiles` | The benchmark images, then for each image two labelled tiles spanning 60% of its long side at either end, cut from the source and fitted within 2,048 px. |

The bank's `original` and `tiles` views on the same questions are the
baselines. Everything else follows the bank: Gemini 3 Flash Preview, web
search off, temperature 0.7, four samples with seeds 0 to 3, the published
vote's prompt, no cache.

## Pilot and a request-size limit

Three questions ran at both views. `dev_Agriculture_3` failed every attempt
with `request_too_large`: its `source_whole` request was 11 MB and its
`source_tiles` request 15 MB, while requests up to 6.3 MB had been answered.
The runner now shrinks source and tile edges in 15% steps until a request
fits `max_request_bytes = 6000000` and records the scale. That applied to 7
questions at `source_whole` and 11 at `source_tiles` (28 and 44 calls), with
edges scaled down to 0.44 at the smallest. Tiles of a shrunk source can
therefore hold fewer pixels than their source has; for most questions the
scale is 1.

## Run

6 December 2026, 12:10 to 13:50 UTC, 16 calls at a time, together with the
[crop experiment](mmmu-dev-gemini-flash-crops-2026-12-06.md). All 728 calls
answered with finish reason `stop` and a valid letter. The route answered
244 attempts with 429 `overloaded` and no usage; retries and one resume
filled every call. The engine reported **$1.25303070**.

| View | Calls | Mean prompt tokens | Mean completion tokens | Reported cost |
| --- | ---: | ---: | ---: | ---: |
| `source_whole` | 364 | 1,281 | 186 | $0.44 |
| `source_tiles` | 364 | 3,533 | 201 | $0.82 |

A full-resolution image costs the same prompt tokens as the benchmark copy
(the bank's `original` averaged 1,359 on all questions): Gemini spends a fixed
budget per image. Tiles cost three images' worth.

The [call table](results/mmmu-dev-gemini-flash-source-tiles-2026-12-06/calls.csv)
has one row per answered call. The full record of every attempt is a
[release asset](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/mmmu-dev-gemini-flash-source-tiles-2026-12-06-calls.jsonl)
(SHA-256 `3269134bd7a72e0f455cc264639a0c20bf039a8a3a2605c611c8376fc01b3b91`).

## Results

On the 91 questions, with paired 95% bootstrap intervals over questions
(10,000 resamples, seed 20261205). Gains are over one original call. The
[summary](results/mmmu-dev-gemini-flash-source-tiles-2026-12-06/summary.json)
holds all 37 policies.

| Policy | Accuracy | Cost per question | Gain over one original call |
| --- | ---: | ---: | ---: |
| One original call | 77.47% | $0.00120 | — |
| One `source_whole` call | 77.20% | $0.00120 | −0.27 pp (−3.57, +3.02) |
| One `tiles` call (1,024 px) | 75.82% | $0.00231 | −1.65 pp (−5.22, +1.92) |
| One `source_tiles` call | 75.82% | $0.00224 | −1.65 pp (−4.40, +1.10) |
| Four original calls, vote | 79.40% | $0.00480 | +1.92 pp (+0.27, +3.85) |
| Original until two agree | 79.40% | $0.00260 | +1.92 pp (+0.27, +3.85) |
| One call per view, vote | 76.86% | $0.00696 | −0.61 pp (−3.04, +1.44) |
| Original, then `tiles`, `source_whole`, `source_tiles` until two agree | 76.70–77.38% | $0.0027–0.0038 | −0.77 to −0.09 pp |

**The hypothesis fails.** Tiles cut from the source score exactly what tiles
of the benchmark copy score, 75.82%, and 1.65 points below the original; the
interval includes zero. The full-resolution whole image scores the same as
the thumbnail. At the model's fixed image budget, more source pixels do not
reach the answer.

**Sampling still wins.** Four original calls, or the original until two
agree, gain 1.9 points on these questions, and no view mix matches that.

The ceiling over the four original samples is 82.42%, and over all 16 calls
86.81%. Views give the model a correct answer on 4 points more questions than the
four original samples reach, without a rule that picks it.

With 91 questions the intervals are wide. A difference of three points is
within them. The result rules out a large gain from source tiles, not a small
one.

## Reproduce

```bash
uv run --locked python -u -m scripts.run_answer_bank run experiments/mmmu-dev-gemini-flash-source-tiles-2026-12-06.toml OUTPUT_DIR
uv run --locked python -m scripts.analyze_answer_bank experiments/mmmu-dev-gemini-flash-source-tiles-2026-12-06.toml OUTPUT_DIR/calls.csv OUTPUT_DIR/summary.json \
  --extra-table experiments/results/mmmu-dev-gemini-flash-answer-bank-2026-12-05/calls.csv \
  --views original,tiles,source_whole,source_tiles
```

A rerun into the same directory resumes the missing calls. The runner needs
the Cloudflare Access sign-in of the grant account. Source revision
`a40568f`.
