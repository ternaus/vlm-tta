# Do the V* Bench views hold up on ZoomBench?

**Status.** Run on 2026-12-15 under the protocol fixed on 2026-12-10, before any model call on this benchmark:
the gain repeats for Gemini and is not confirmed for Haiku ([results](#results)). Configurations:
[Gemini](zoombench-views-gemini-flash-2026-12-10.toml), [Haiku](zoombench-views-claude-haiku-2026-12-10.toml),
[comparison](zoombench-views-comparison-2026-12-10.toml).

**Question.** On [V* Bench](vstar-zoom-probe-2026-12-10.md), `grid` beat repeated answers on the original image for
both models and `localized` for Gemini. Does this repeat on questions that played no part in choosing the views?

## Data

[ZoomBench](https://huggingface.co/datasets/inclusionAI/ZoomBench), revision
`b788097e57d30510c6877824833234a73bf80d25`, one Parquet file of 4,028,326,668 bytes (SHA-256
`d44ebda2eda485cba055181f4e6dc50c42f81b5d0f7e936bf427fa01502a391a`). Of its 845 questions we use the 621
multiple-choice ones (606 with four options, 15 with two). The 224 open-ended counting questions are left out.
All 621 are the test set: nothing is tuned on them, and V* Bench serves as the development data.

According to [the authors](https://arxiv.org/abs/2602.11858), Gemini 2.5 Pro wrote the questions, people verified
them and very easy ones were dropped. The sources are PNG images with a median long edge of 2,250 px. The annotated
key region covers 3.7% of its image at the median, against 0.064% on V* Bench.

**Licence.** The dataset card says Apache 2.0. The origin of the images is not stated for this benchmark, so this
repository holds question IDs, answers and metrics, and no images.

## Protocol

Models, prompts, answer pattern, image caps and JPEG encoding, four samples per view at temperature 0.7, web search
and caching off: all as in the V* Bench probe. Views: `original`, `grid`, `localized`, and `oracle`, the crop around
the annotated region, which is a diagnostic upper bound and never a policy.

The eight primary comparisons are those of the V* step 2, under one Holm adjustment: for each model and each of
`grid` and `localized`, a vote of four against a vote of four `original` answers, and `original` then the view with
stopping at two agreeing answers against the same rule on `original` alone.

## Power and cost

With 621 questions and arms that differ on a quarter of them, the 95% interval of a difference is about ±4 points,
and 80% power needs about 6 points. At V* prices per question the run is 19,872 answer calls and about $58, with
budgets of $25 (Gemini) and $65 (Haiku). It runs on the GCP VM.

## Results

For Gemini both views beat repeated answers to the original image, and `localized` adds 13 points. For Haiku
`grid` is ahead by 3 points, which does not survive the Holm adjustment.

| Accuracy, one call / vote of four, % | Gemini | Haiku |
| --- | --- | --- |
| `original` | 64.13 / 63.65 | 42.47 / 43.48 |
| `grid` | 70.17 / 70.33 | 45.97 / 46.74 |
| `localized` | 75.97 / 76.69 | 45.17 / 45.41 |
| `oracle` (upper bound) | 78.50 / 78.42 | 53.30 / 53.26 |

The eight primary comparisons, Holm-adjusted together:

| Difference in points (95% interval), Holm p | Gemini | Haiku |
| --- | --- | --- |
| `grid` vote minus `original` vote | +6.68 (4.31 to 9.10), <0.001 | +3.26 (0.04 to 6.44), 0.14 |
| `original` then `grid`, stopping, minus `original` stopping | +6.33 (4.27 to 8.49), <0.001 | +3.31 (0.65 to 6.03), 0.060 |
| `localized` vote minus `original` vote | +13.04 (9.90 to 16.22), <0.001 | +1.93 (-1.13 to 4.99), 0.47 |
| `original` then `localized`, stopping, minus `original` stopping | +12.31 (9.55 to 15.15), <0.001 | +1.42 (-1.11 to 3.97), 0.47 |

| Cost per question, USD (answer calls per question) | Gemini | Haiku |
| --- | --- | --- |
| `original`, vote of four (4) | 0.00285 | 0.00825 |
| `localized`, one sample (1, plus its box request) | 0.00198 | 0.00456 |
| `original` then `grid`, stopping (2.19 / 2.36) | 0.00394 | 0.01319 |
| `original` then `localized`, stopping (2.25 / 2.32) | 0.00318 | 0.00808 |

For Gemini one `localized` sample is 12 points above four `original` samples and cheaper. This comparison was not
planned, so it is descriptive.

A box was parsed in 2,472 of 2,484 Gemini `localized` calls and 2,475 Haiku calls. The centre of the annotated
region fell inside the widened box in 74% of Gemini calls and 45% of Haiku calls, the same split as on V* Bench.

### Calls and cost

All 19,872 answer calls answered, caching off. Reported cost: $16.52 (Gemini, of which $1.81 for boxes) and $43.19
(Haiku, $4.83 for boxes), plus $0.29 for the pilot. Replies with no letter: none for Gemini, 48 for Haiku (14
`original`, 26 `grid`, 8 `localized`).

Failed attempts, all retried: 323 for Gemini (253 `internal_error`, 62 `inference_outcome_unknown`, 8
`execution_failed`) and 75 for Haiku (54, 14 and 7 of `inference_outcome_unknown`, `execution_failed` and
`internal_error`). The reported cost may omit requests whose outcome is unknown.

Median / p95 latency in seconds with eight concurrent calls per model: `original` 12.0 / 25.3 and 13.3 / 26.3,
`oracle` 12.3 / 25.0 and 14.2 / 27.2, `grid` 16.2 / 29.8 and 19.5 / 33.8, `localized` with its box request
25.0 / 45.7 and 28.5 / 48.9 (Gemini and Haiku).

## What this shows and what it does not

- The V* Bench result repeats for Gemini on a three times larger benchmark that played no part in choosing the views.
- For Haiku it is not confirmed: the differences are positive and too small for this test.
- `localized` is only as good as the model's boxes.
- ZoomBench, like V* Bench, is built so that small details decide. On MMMU the views did not help.

## Deviations

- **Pilot.** Three questions, 48 calls a model, ran before the full run to check the loader and the request sizes.
  Its records are not part of the results.
- **Image preparation, before the full run.** Loading took 14 minutes and 7.7 GB per model. Images are now converted
  without a PNG round trip, in threads, and the Parquet file is read without pre-buffering. The converted originals
  are byte-identical to those of the pilot. The VM was enlarged to `e2-standard-4` with a 20 GB disk.
- **Gemini outage.** No Gemini call succeeded between 14:32 and 15:29 UTC
  ([screamingface#2393](https://github.com/ScreamingFace/screamingface/issues/2393)). The runner stopped after 16
  failures in a row and resumed; answered calls were kept and nothing was changed.

## Raw calls

Release assets:

- [Gemini](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/zoombench-views-gemini-flash-2026-12-10-calls.jsonl),
  SHA-256 `689269706de0da3e54a3793cca5078ebeda9c31fe6b13720f543b49bfa8b05ef`
- [Haiku](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/zoombench-views-claude-haiku-2026-12-10-calls.jsonl),
  SHA-256 `4afc3265c104c13ca2deba246eb7fedb6c7b38f7c3b00d2b1ebc9bc7b144e950`

The per-call tables are committed compressed, as `calls.csv.gz` next to each bank; the scoring script reads them
directly.
