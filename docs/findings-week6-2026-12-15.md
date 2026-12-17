# Week 6 results: image views with fixed and adaptive policies

Status on 2026-12-16. Gemini 3 Flash Preview and Claude Haiku 4.5, plus Qwen4 Max on held-out MMMU, four samples per
view, web search and caching off.

## Short version

Image views help when the answer depends on a small detail, and only as much as the model can find that detail. On
ZoomBench, Gemini gains 13 points from a crop of the region it picks itself. On MMMU, views do not beat repeating the
same image, on the development questions and on the held-out ones.

## Policies

- **Same-image vote** (baseline): four answers to the original image, majority vote.
- **`grid`** (fixed views): the original plus four overlapping tiles of the source, the same for every question.
- **`localized`** (adaptive view): the model first boxes the region the question needs, then answers from the original
  plus that crop.
- **Stopping** (adaptive calls): one answer on the original, then answers with the view until two agree.

## ZoomBench, 621 questions, the confirmation

Protocol fixed before the first call; nothing was tuned on these questions.
[Experiment](../experiments/zoombench-views-confirmation-2026-12-10.md).

| Accuracy of a vote of four, % | Gemini | Haiku |
| --- | --- | --- |
| same image | 63.65 | 43.48 |
| `grid` | 70.33 | 46.74 |
| `localized` | 76.69 | 45.41 |

Gemini: both views and both stopping rules beat their same-image baselines, Holm p < 0.001. Haiku: no comparison
passes the Holm adjustment.

## V* Bench, 191 questions, the development data

The views were chosen here, so this is exploratory.
[Experiment](../experiments/vstar-zoom-probe-2026-12-10.md).

| Accuracy of a vote of four, % | Gemini | Haiku |
| --- | --- | --- |
| same image | 86.39 | 55.50 |
| `grid` | 93.46 | 64.14 |
| `localized` | 94.50 | 56.98 |

Sending the original at its source resolution does not explain the gain.

## MMMU, 565 held-out questions

Protocol and policies frozen on 2026-12-07, before any held-out call.
[Experiment and all eleven comparisons](../experiments/mmmu-heldout-comparison-2026-12-07.md).

| Method of the proposal, accuracy, % | Gemini | Haiku | Qwen |
| --- | --- | --- | --- |
| Single pass | 84.38 | 71.11 | 87.57 |
| Same-image resampling | 84.87 | 71.28 | 87.96 |
| Fixed-view TTA | 84.52 | 72.12 | 87.29 |
| Disagreement-triggered TTA | 84.44 | 71.83 | 87.11 |
| Cross-model ensemble, one call each | 86.95 for all three | | |

No comparison passes the Holm adjustment. Qwen alone beats the one-call-each ensemble by 1.02 points, not detectably.

## MMMU, 423 development questions

No view beats the original, and at equal calls a vote over views loses to repeated answers. Stopping once two answers
agree matches the four-call vote at about half its cost.
[Findings](findings-development-2026-12-06.md).

## Limitations

- The gain depends on the benchmark: ZoomBench and V* Bench are built so that small details decide, MMMU is not.
- It depends on the model: the annotated region's centre falls inside Haiku's box in 45% of ZoomBench calls and inside
  Gemini's in 74%.
- These runs call the models through the ScreamingFace engine but are not leaderboard entries: hosted benchmarks have
  no per-case image views ([screamingface#2273](https://github.com/ScreamingFace/screamingface/issues/2273)).
- The MMMU views are cut from the benchmark's 1,024 px images, so a tile adds no pixels the model has not seen.
