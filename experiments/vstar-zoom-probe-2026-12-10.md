# Does zooming help where detail decides? A probe on V* Bench

**Status.** Both steps and the full-resolution control finished on 2026-12-10. Step 1 configurations: [Gemini](vstar-zoom-gemini-flash-2026-12-10.toml),
[Haiku](vstar-zoom-claude-haiku-2026-12-10.toml), [comparison](vstar-zoom-comparison-2026-12-10.toml).

**Question.** On MMMU no image view beat the original, and few errors there were perception errors
([development findings](../docs/findings-development-2026-12-06.md)). Do views help on questions that depend
on a small part of a large image, and do they beat repeated answers on the unchanged image?

## Data

[V* Bench](https://huggingface.co/datasets/craigwu/vstar_bench), revision
`d9ae62c903da0c98336e85c5ee89cd863b04b4da`, not gated. `test_questions.jsonl` holds 191 questions:

| Category | Questions | Options in the sampled record |
| --- | --- | --- |
| `direct_attributes` | 115 | 4 |
| `relative_position` | 76 | 2 |

Each image has an annotation file that names the target objects and, per the
[authors' README](https://github.com/penghao-wu/vstar), their boxes. The `OCR` and `GPT4V-hard` folders are
not in the question file and are left out. The 235 images in the repository total 378 MB (median 1.5 MB,
largest 22 MB); their pixel sizes are not yet known.

**Licence.** The Hugging Face repository has no dataset card or licence. The authors' code repository is MIT,
which does not clearly cover the images, and the `sa_` file names point to SA-1B, which has its own terms. This
repository will hold question IDs, answers and metrics, and no images.

## Views

| View | Images sent | Role |
| --- | --- | --- |
| `original` | The source image, long edge capped at 2,048 px | Baseline |
| `grid` | `original`, then 2×2 labelled tiles from the source, each 60% of width and height | The tested view |
| `oracle` | `original`, then a crop around the annotated targets | Diagnostic upper bound, never a policy |

Tiles and crops are cut from the full-resolution source and capped at 1,536 px. Images that are resized or
cropped are sent as JPEG at quality 95. The `oracle` crop is one box around all targets, widened by 5% of the
source's long side. The 191 sources have long edges of 1,690 to 5,759 px (median 2,250), and a target box covers
0.064% of its image at the median. Each view gets four samples at
temperature 0.7, web search and caching off. Models: Gemini 3 Flash Preview and Claude Haiku 4.5.

## Two steps with a stop rule

1. Run `original` and `oracle`. If, for a model, one `oracle` call beats one `original` call by less than
   5 points, zooming has too little to add: stop for that model.
2. Otherwise run `grid` and compare, at four calls each: a `grid` vote against an `original` vote, and one
   `original` plus three `grid` calls with stopping at two agreeing answers against the same rule on
   `original` alone.

## What 191 questions can show

If the two arms differ on about 20% of questions, the 95% interval of their difference is about ±6 points,
and an effect needs about 9 points to be detected with 80% power. A smaller gain will stay undecided. There is
no held-out split: the views and rules above are fixed before the first call, and the result is exploratory.

## Cost

Estimated from list prices and the token counts of the MMMU banks, with about 1,100 input tokens per image
for Gemini and 1,600 for Haiku. Actual image sizes may move it by half either way.

| Step | Calls | Estimate |
| --- | --- | --- |
| 1: `original` and `oracle`, both models | 3,056 | $8 |
| 2: `grid`, both models | 1,528 | $10 |
| Total | 4,584 | $18, budget $25 |

The calls run on the GCP VM, because large uploads failed from a laptop. Request sizes stay under the 6.3 MB
that the MMMU bank sent successfully.

## Pilot

Three questions, 24 calls per model, all answered; $0.023 (Gemini) and $0.050 (Haiku). At these prices step 1
costs about $5. One Haiku reply ended with `The answer is **(A) rubber**`, so the answer pattern accepts that
form too. It was changed before the full run.

## Step 1 results

Both models pass the 5-point rule: a crop of the right region helps a great deal here.

| Accuracy, % | Gemini | Haiku |
| --- | --- | --- |
| `original`, one call | 86.39 | 51.70 |
| `original`, vote of four | 86.39 | 55.50 |
| `oracle`, one call | 98.56 | 73.30 |
| `oracle`, vote of four | 98.95 | 74.08 |
| `oracle` minus `original`, one call (95% interval) | +12.17 (8.12 to 16.49) | +21.60 (15.45 to 27.75) |

Both differences have Holm-adjusted p below 0.001. Of the questions wrong in all four `original` samples, `oracle`
was right in at least three of four samples on 15 of 15 (Gemini) and 33 of 74 (Haiku). `oracle` uses the annotated
boxes, so these are upper bounds, not a usable method.

| Gemini / Haiku | `original` | `oracle` |
| --- | --- | --- |
| `direct_attributes` accuracy, % | 87.83 / 48.48 | 99.78 / 73.91 |
| `relative_position` accuracy, % | 84.21 / 56.58 | 96.71 / 72.37 |
| Replies with no letter | 0 / 88 | 0 / 12 |
| Median / p95 latency, s | 10.8 / 24.8 (Gemini), 12.5 / 27.5 (Haiku) | 11.4 / 25.7 (Gemini), 12.1 / 28.3 (Haiku) |

Haiku's replies with no letter are refusals such as `Unable to determine`, and they count as wrong. Counting each
as a random guess instead gives 55.96% for `original` and 74.02% for `oracle`.

All 3,056 calls answered with no failed attempt, caching off. Reported cost: $1.45 (Gemini) and $3.18 (Haiku).

## Step 2 results

Views that need no annotation beat the original image. `grid` helps both models. `localized` helps Gemini and not Haiku.

| Accuracy, % | Gemini | Haiku |
| --- | --- | --- |
| `original`, vote of four | 86.39 | 55.50 |
| `grid`, one call / vote of four | 93.59 / 93.46 | 61.13 / 64.14 |
| `localized`, one call / vote of four | 94.11 / 94.50 | 52.62 / 56.98 |
| `oracle`, vote of four (upper bound) | 98.95 | 74.08 |

The eight primary comparisons, Holm-adjusted together:

| Difference in points (95% interval), Holm p | Gemini | Haiku |
| --- | --- | --- |
| `grid` vote minus `original` vote | +7.07 (2.88 to 11.52), 0.010 | +8.64 (2.36 to 14.92), 0.035 |
| `original` then `grid`, stopping, minus `original` stopping | +7.33 (3.62 to 11.26), <0.001 | +7.59 (1.82 to 13.45), 0.035 |
| `localized` vote minus `original` vote | +8.12 (3.93 to 12.30), 0.002 | +1.48 (-3.40 to 6.46), 1.0 |
| `original` then `localized`, stopping, minus `original` stopping | +7.88 (4.23 to 11.71), <0.001 | +0.26 (-3.52 to 4.11), 1.0 |

For Gemini one view sample is already above four `original` samples, and cheaper. This comparison was not planned,
so it is descriptive. Voting over views adds under one point.

| Cost per question, USD (answer calls per question) | Gemini | Haiku |
| --- | --- | --- |
| `original`, vote of four (4) | 0.00277 | 0.00829 |
| `localized`, one sample (1, plus its box request) | 0.00195 | 0.00466 |
| `original` then `grid`, stopping (2.12 / 2.47) | 0.00337 | 0.01405 |
| `original` then `localized`, stopping (2.12 / 2.48) | 0.00288 | 0.00912 |

### Where the gain comes from

| Gemini / Haiku | `grid` | `localized` | `oracle` |
| --- | --- | --- | --- |
| `direct_attributes` accuracy, % | 96.52 / 62.39 | 97.39 / 51.96 | 99.78 / 73.91 |
| `relative_position` accuracy, % | 89.14 / 59.21 | 89.14 / 53.62 | 96.71 / 72.37 |
| Right in 3+ of 4 samples, of the questions `original` always missed (15 / 74) | 11 / 23 | 11 / 4 | 15 / 33 |
| Right in at most 1 of 4, of the questions `original` always got | 2 / 4 | 1 / 5 | 0 / 3 |
| Replies with no letter | 0 / 50 | 0 / 78 | 0 / 12 |
| Median / p95 latency, s (Gemini) | 16.4 / 42.0 | 20.3 / 41.2 | 11.4 / 25.7 |
| Median / p95 latency, s (Haiku) | 19.9 / 40.8 | 22.8 / 46.0 | 12.1 / 28.3 |

Haiku's `localized` result follows its boxes. A box was parsed in 706 of 764 calls and a crop was sent in 665; the
centres of all annotated targets fell inside the widened box in 273 calls (36%). Gemini: 752, 752 and 645 (84%).

Counting Haiku's letterless replies as random guesses gives 63.61% for one `grid` call and 56.32% for one
`localized` call. Seven of them, all
`grid`, end with a hedged choice such as `**(A) left**` without `ANSWER:`; they stay unscored, as the pattern was
not changed again.

### Calls and cost

All 3,056 calls answered, caching off. Reported cost: $3.31 (Gemini, of which $0.55 for boxes) and $9.74 (Haiku,
$1.63 for boxes), plus $0.42 for the pilot. There were 48 failed attempts: 13 `engine_unreachable`, 33
`inference_outcome_unknown`, one `execution_failed` and one `internal_error`. The reported cost may omit requests
whose outcome is unknown. Latencies were measured with eight concurrent calls per model.

## What this shows and what it does not

- On V* Bench, unlike MMMU, views of the source image beat repeating the same image, without using annotation.
- Which view works depends on the model: `localized` is only as good as the model's boxes.
- The result is exploratory: 191 questions, no held-out split, one benchmark built so that small details decide.
- The 2,048 px cap on `original` does not explain the gain; see the control below. Token counts suggest that a view adds
  a separate image, with its own token budget, for a part of the source.

## Full-resolution control: plan

Added after step 2, before any of its calls. `original` was capped at 2,048 px while tiles and crops were cut from
the source, so the cap could explain part of the gain. The control repeats `original` with the source file unchanged,
four samples per model (1,528 calls, about $3).

The cap is mild: 171 of 191 sources exceed it, but the median long edge is 2,250 px and only 21 exceed 2,500 px.
Prompt tokens of the step 1 `original` calls do not grow with source size (median 1,148 for Gemini and about 1,640
for Haiku, both below and above 2,500 px), which suggests that the provider resizes every image to a fixed budget.
No gain from the control is expected.

Six primary comparisons under one Holm adjustment, per model: the full-resolution vote against the capped vote, and
the `grid` and `localized` votes against the full-resolution vote. Configurations:
[Gemini](vstar-zoom-fullres-gemini-flash-2026-12-10.toml), [Haiku](vstar-zoom-fullres-claude-haiku-2026-12-10.toml),
[comparison](vstar-zoom-fullres-comparison-2026-12-10.toml).

## Full-resolution control: results

Sending the source file unchanged does not help. The views still win where they won before.

| Accuracy of a vote of four, % | Gemini | Haiku |
| --- | --- | --- |
| `original`, capped at 2,048 px | 86.39 | 55.50 |
| `original`, source resolution | 87.17 | 54.19 |
| `grid` | 93.46 | 64.14 |
| `localized` | 94.50 | 56.98 |

| Difference in points (95% interval), Holm p | Gemini | Haiku |
| --- | --- | --- |
| source resolution minus capped | +0.79 (-2.36 to 3.93), 1.0 | -1.31 (-5.50 to 2.88), 1.0 |
| `grid` minus source resolution | +6.28 (1.83 to 10.99), 0.042 | +9.95 (3.66 to 16.49), 0.014 |
| `localized` minus source resolution | +7.33 (3.14 to 11.78), 0.008 | +2.79 (-2.44 to 8.03), 0.99 |

Median prompt tokens stayed at 1,148 (Gemini) and went from 1,644 to 1,616 (Haiku). All 1,528 calls answered;
78 Haiku replies had no letter (88 when capped). Reported cost: $0.53 and $1.58. One Haiku attempt failed with
`engine_contract_error`, HTTP 409, trace `cdeaee5f51f188ddd95fa915d06cd046`; its retry succeeded.

## Deviations

- **Answer pattern, fixed after the run.** The first full-run pattern rejected a parenthesized letter such as
  `ANSWER: (A)`, which is how the questions write their options, and dropped 56 Gemini replies. The pattern now
  accepts it, and the tables were rebuilt from the raw replies with no new calls. Before the fix the differences were
  +17.41 (Gemini) and +21.73 (Haiku), so the decision is the same. No MMMU development reply was affected.
- **`localized` added to step 2**, after step 1 and before any step 2 call. The model first boxes the region the
  question needs, then answers from the original plus that crop, with the same 5% widening as `oracle`. Each sample
  makes its own box. Its comparisons mirror those of `grid`, giving eight primary comparisons under one Holm
  adjustment. Configurations: [Gemini](vstar-zoom-step2-gemini-flash-2026-12-10.toml),
  [Haiku](vstar-zoom-step2-claude-haiku-2026-12-10.toml), [comparison](vstar-zoom-step2-comparison-2026-12-10.toml).
  The `original` samples are those of step 1. Estimated cost: $17.
- **Box parser, fixed after the step 2 pilot and before the full run.** Gemini sometimes numbers a lone image 0,
  and those boxes were dropped. The pilot records are not part of the results.
- **Image preparation moved off the event loop during step 2.** Cropping and encoding blocked the loop and requests
  failed with connection timeouts. The run was restarted with the fix; answered calls were kept, and the images and
  prompts sent are unchanged.

## Raw calls

Release assets:

- [Step 1, Gemini](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/vstar-zoom-gemini-flash-2026-12-10-calls.jsonl),
  SHA-256 `5929da2a68e060ad0c28d0da0795e992f5b43d72151b3f81e2feef9d8a76c3da`
- [Step 1, Haiku](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/vstar-zoom-claude-haiku-2026-12-10-calls.jsonl),
  SHA-256 `e9714e009b7beb717b0e3e642b5ce66904b3034b54e05de39a20a5e119955fa1`
- [Step 2, Gemini](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/vstar-zoom-step2-gemini-flash-2026-12-10-calls.jsonl),
  SHA-256 `a29b75de1bc51db91bd44b4ad558085b7f7ad11d9817d910c6c469ac596ef8f8`
- [Step 2, Haiku](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/vstar-zoom-step2-claude-haiku-2026-12-10-calls.jsonl),
  SHA-256 `59a17a035ae213ae139b1e93dadaf83be81664fffd0c28f65f1992e2c1d67e62`
- [Full-resolution control, Gemini](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/vstar-zoom-fullres-gemini-flash-2026-12-10-calls.jsonl),
  SHA-256 `db362d8f8e6eda2b3129a57ff976fe908a446b9817ca33d268dacd9cfdf1038c`
- [Full-resolution control, Haiku](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/vstar-zoom-fullres-claude-haiku-2026-12-10-calls.jsonl),
  SHA-256 `4e51c792d131f6ee829b9fc26f3a692564331b555787c1da5212fa8d8c643db4`
