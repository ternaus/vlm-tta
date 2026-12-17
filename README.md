# VLM TTA

Research on budgeted visual test-time augmentation for frozen vision-language
models. The study asks whether different image views improve accuracy at a given
inference cost compared with repeated answers to the same image.

The planned comparisons are single-pass inference, same-image resampling with
voting, fixed-view TTA, disagreement-triggered TTA, and a cross-model ensemble.
The initial target is an explicitly versioned, image-bearing multiple-choice
subset of [MMMU](https://mmmu-benchmark.github.io/), with experiments across two
VLM families. Results will include measured cost, latency, paired uncertainty
estimates, ablations, and failure cases.

## Published baselines

Both baselines use Gemini 3 Flash Preview on the same 847 MMMU multiple-choice
`validation` questions at benchmark revision `5b008891134ef4c1`.

| Method | Accuracy | Inference cost | Results |
| --- | ---: | ---: | --- |
| Single pass | 83.59% (708/847) | $1.26 | [Leaderboard](https://leaderboard.screamingface.ai/v1/public/scores/020151ad-8990-4133-bf21-806b0ad99d09) · [Artifacts](experiments/mmmu-validation-gemini-flash-gcp-2026-11-15.md) |
| Four same-image calls with voting | 86.19% (730/847) | $5.10 | [Leaderboard](https://leaderboard.screamingface.ai/v1/public/scores/e9cf5228-be44-4260-b752-fae652c8534e) · [Artifacts](experiments/mmmu-validation-gemini-flash-same-image-vote-2026-11-17-gcp.md) |

The four-call run uses temperature 0.7 and a 4096-token output limit. The
single-pass run uses temperature 0 and a 1024-token limit. Image bytes also
differed between runs on two questions, which both methods answered correctly.

## Image views

Views of the source image beat repeating the same image when a small detail decides the answer. Accuracy of a vote of
four on [ZoomBench](experiments/zoombench-views-confirmation-2026-12-10.md), 621 questions that played no part in
choosing the views:

| Input | Gemini 3 Flash | Claude Haiku 4.5 |
| --- | ---: | ---: |
| Same image | 63.65% | 43.48% |
| Original plus four tiles | 70.33% | 46.74% |
| Original plus a crop the model picked | 76.69% | 45.41% |

The Gemini gains pass the Holm adjustment; the Haiku ones do not. On MMMU, views do not help: on 565
[held-out questions](experiments/mmmu-heldout-comparison-2026-12-07.md), with policies frozen beforehand, no view
policy differs detectably from repeating the same image for Gemini, Claude Haiku or Qwen. The
[week 6 findings](docs/findings-week6-2026-12-15.md) give the full picture and its limits.

## Research documents

- [Research question and evaluation](docs/research.md): the five comparisons,
  image-view constraints, data protocol, measurements, and expected outputs.
- [Grant commitments and milestones](docs/grant-commitments.md): the submitted
  deliverables, relative schedule, publication obligations, and compute budget.
- [ScreamingFace integration](docs/screamingface-integration.md): verified upstream
  components, remaining implementation work, and decisions needed before coding.

## Research support

Vladimir Iglovikov, Albumentations LLC. This research is supported by the
[OpenMined Ensembles & Routing programme](https://openmined.org/research/grants/).
Integration with [ScreamingFace](https://github.com/ScreamingFace/screamingface)
is part of the research scope. Both improvements and well-supported negative
results will be reported.

## Development

Use Python 3.12 or 3.13 and [uv](https://docs.astral.sh/uv/):

```bash
uv sync --locked --extra dev
uv run --locked --extra dev pre-commit install
uv run --locked --extra dev pre-commit run --all-files
```

The quality configuration follows
[VoxelPipe](https://github.com/albumentations-team/voxelpipe/tree/ee7d5507ef368a6169844c7021bcab5b7fae1195):
Ruff lint and formatting, protected complexity diagnostics, mypy, Pyrefly,
lockfile validation, repository hygiene, spelling, OpenCV RGB usage, and NumPy
assertion checks. Runtime dependencies are added when an implementation needs
them. Complexity rules stay enabled in tests too, and a local hook keeps Ruff's
default complexity limits from being overridden.

Behavior tests belong in `tests/`. Run them with
`uv run --locked --extra dev pytest`. CI runs pytest when test modules are
present. Automated tests run on CPU without paid model calls.

CI checks Python 3.12 and 3.13, runs pre-commit, and verifies that a built wheel
installs and imports in an isolated environment.

## License

Original code and recipes are licensed under [Apache License 2.0](LICENSE).
Third-party models and datasets retain their own licenses.
