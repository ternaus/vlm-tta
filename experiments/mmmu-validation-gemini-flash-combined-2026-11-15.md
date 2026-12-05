# Combined MMMU validation result for Gemini 3 Flash Preview

**Accuracy: 84.53% (716 of 847).** Every case in benchmark revision `5b008891134ef4c1` has one selected answer. The [case CSV](results/mmmu-validation-gemini-flash-combined-2026-11-15/answers.csv) records the grader's parsed choice, binary score, and source for every case.

| Source | Token limit | Selected answers | Correct | Capture |
| --- | ---: | ---: | ---: | --- |
| [Baseline report](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/mmmu-validation-gemini-flash-gcp-2026-11-15-report.json) | 1,024 | 832 | 708 | [Complete capture record](results/mmmu-validation-gemini-flash-gcp-2026-11-15/summary.json), `8cba65f5-a510-4c4f-8a8a-a466b7ff7bc6` |
| [Retry report](results/mmmu-validation-gemini-flash-truncated-4096-2026-11-15/report.json) | 4,096 | 15 | 8 | [Complete capture record](results/mmmu-validation-gemini-flash-truncated-4096-2026-11-15/summary.json), `388a26f3-347f-4719-8c4e-8f26364dfe15` |
| **Combined** | | **847** | **716** | |

The 3.6 MB baseline report is attached to the [experiment artifacts release](https://github.com/ternaus/vlm-tta/releases/tag/experiment-artifacts) rather than stored in the repository. Its SHA-256 is `fd0a1fb239381953d9f2dce7e85a1486974f76218d246bfdb346c1cb413dc557`.

Join the reports by `case_id`. Use the retry only where the baseline stopped at the token limit (`finish_reason=length`). The retry IDs match those 15 cases exactly. Both reports use the same benchmark revision, and the serialized inputs match for all 15 replacements. Every selected answer is one of its case's offered choices. The combined accuracy is the sum of the selected case scores divided by 847.

The [original single-pass score](mmmu-validation-gemini-flash-gcp-2026-11-15.md#results) is 83.59% (708 of 847). The combined score comes from the two passes and uses the two existing capture IDs. ScreamingFace calls these IDs [pinned caches](https://docs.screamingface.ai/sf-client/api/candidate-result).
