# Gemini 3 Flash Preview retry for 15 truncated MMMU answers

[Configuration](mmmu-validation-gemini-flash-truncated-4096-2026-11-15.toml) · [Full validation baseline](mmmu-validation-gemini-flash-gcp-2026-11-15.md) · [GCP VM](https://console.cloud.google.com/compute/instancesDetail/zones/us-central1-a/instances/vlm-tta-mmmu-val-20261114?project=albumentations)

The full validation run hit its 1,024-token cap on 15 of 847 cases, and the grader extracted no answer choice on those cases. Raising the cap to 4,096 tests whether the model can finish and provide a choice for each of those 15 cases.

The retry selects only the case IDs with `finish_reason=length` in the [baseline report](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/mmmu-validation-gemini-flash-gcp-2026-11-15-report.json). It uses the same hosted benchmark revision, images, prompt, model, temperature, grader, and cache policy. It requests a separate capture. The baseline remains the record of the original 847-case run.

The baseline logged 19,140 input tokens across the 15 truncated requests. At the rates implied by its reported cost, the same input and the maximum 61,440 output tokens would cost about USD 0.194 in inference. The planning budget is USD 0.25.

Use the locked environment with ScreamingFace 0.1.12 and the existing grant authentication:

```bash
uv run --locked --extra dev --with screamingface==0.1.12 python -u scripts/run_mmmu_validation.py \
  experiments/mmmu-validation-gemini-flash-truncated-4096-2026-11-15.toml results-truncated-4096
```

The runner and lockfile SHA-256 are `55e823d31a83543a178b647c17edbcbb91123364648e7f3bbac263d801c6b196` and `78d6fa90a8f9475db6c3b0aa23fc4a291be4718429b78b98b19e2dc51c34999f`. The existing GCP VM runs the client with a two-hour service limit. Verify the selected IDs, count the answer choices extracted by the grader, and check that capture is complete and has a frozen copy ID.

## Results

The evaluation finished on November 15 at 11:43:06 UTC after 111 seconds. The [report](results/mmmu-validation-gemini-flash-truncated-4096-2026-11-15/report.json), [summary](results/mmmu-validation-gemini-flash-truncated-4096-2026-11-15/summary.json), [provider events](results/mmmu-validation-gemini-flash-truncated-4096-2026-11-15/events.jsonl), [recipe](results/mmmu-validation-gemini-flash-truncated-4096-2026-11-15/recipe.url4), and [run config](results/mmmu-validation-gemini-flash-truncated-4096-2026-11-15/config.toml) match the VM files by SHA-256.

The report contains the exact 15 case IDs and the same serialized inputs as the baseline. The grader extracted one of the offered answer choices on every case. All 15 calls ended with `stop`, and the longest output used 2,353 tokens.

| Measure | Result |
| --- | --- |
| Accuracy on the selected cases | 8 of 15 (53.33%) |
| Capture | Complete, with a frozen copy ID and no partial reasons |
| Provider calls | 15, with zero case retries and cache hits |
| Input and output tokens | 19,140 input and 17,987 output |
| Inference cost | USD 0.0635310, reported as complete |
