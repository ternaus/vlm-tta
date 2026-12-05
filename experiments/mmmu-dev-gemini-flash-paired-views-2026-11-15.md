# Four image views versus four same-image responses on MMMU dev

[Configuration](mmmu-dev-gemini-flash-paired-views-2026-11-15.toml) · [Previous dev run](../docs/experiment-handoff-2026-11-13.md) · [Previous HTTPS probe](mmmu-dev-https-2026-11-13.md)

This paired pilot tests whether four deterministic image views yield more correct answers than four samples from an unchanged image. Both arms use Gemini 3 Flash Preview, the same question text, options, generation parameters, and voting rule. Each arm gets four fresh calls on each of the 141 image-bearing multiple-choice questions from the pinned MMMU dev split. The sorted ID checksum covers UTF-8 case IDs, one per line, with a final newline.

The unchanged input is the complete source image downscaled to fit 1024 px on its longest edge. The varied arm uses that input, a 512 px version, the unchanged input plus a labelled center crop, and the unchanged input plus two labelled tiles anchored at either end of the longest axis. Crops are made from the same 1024 px source used by the control. Each center crop spans 60% of both axes. Each tile spans 60% of the long axis and the full short axis. Preserve image order and label each added crop with its source image number. Use the last validly formatted option as the model response. Give the answer with the most valid votes priority, breaking a tie by scheduled view order. Count an arm as incorrect when it has no valid response.

The two arms schedule 1,128 model calls in all. The previous average provider cost on the full validation run projects about USD 1.68 for the same token mix. At 4,000 input tokens and 4,096 output tokens per call, the previous implied rates project USD 16.12, before changes in the token mix or price. The planning budget is USD 20 in grant credits.

Record exact image hashes, model and transport settings, per-call response and usage, per-case vote, and provider and client latency. For each arm, report accuracy, valid-answer coverage, total reported cost, median and p95 time from first dispatch through completed vote, and the paired counts of improved and regressed answers. Measure image preparation separately. The calls for an arm run concurrently with up to four workers, and the order of the arms alternates across the sorted questions.

## Grant transport preflight

The prepared cases matched the prior 141 question IDs and 149 source images. Encoding each view in an inline URL4 query produced the following sizes.

| View | Median query bytes | Maximum query bytes |
| --- | ---: | ---: |
| Original, 1024 px cap | 26,064 | 250,496 |
| Reduced, 512 px cap | 17,783 | 123,395 |
| Original and center crop | 37,770 | 340,194 |
| Original and two tiles | 58,992 | 552,828 |

Authenticated synthetic URL4 expressions returned HTTP 200 at about 28 KB and HTTP 431 at about 60 KB. The authenticated SDK in GCP could read the existing MMMU benchmark, but a normal public HTTPS source returned `resolution_failed` with no provider events. The scoped blob upload of a small synthetic PNG timed out from both the local client and GCP. The upstream [attachment connector PR](https://github.com/ScreamingFace/screamingface/pull/1588) was open when checked.

No pilot cases were submitted and no provider calls were observed during preflight. Accuracy, inference cost, and latency are pending a verified grant transport that delivers full image bytes to the model.
