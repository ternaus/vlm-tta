# Gemini 3 Flash Preview on hosted MMMU validation

[Configuration](mmmu-validation-gemini-flash-single-pass-2026-11-13.toml)

This single-pass experiment establishes the accuracy, coverage, cost and
latency of one Gemini 3 Flash Preview call per question on all 847 cases
of ScreamingFace's built-in MMMU multiple-choice validation benchmark. It
keeps the generation settings from the development run. The hosted
benchmark supplies its own question formatting, image preprocessing and
scorer. The benchmark controls web search and disables it for MMMU. Its image importer preserves aspect ratio and bounds the long edge at
1024 px. The development and validation scores reflect different questions and
preprocessing. [Benchmark audit](https://github.com/ScreamingFace/screamingface/blob/bc951ce61e3ecf72bae3c2954c1c41eb319992f4/apps/screamingface-engine/docs/benchmarks-fidelity/inspect-mmmu_multiple_choice.md)

The workload is one evaluation of 847 cases, with capture enabled and response
cache reuse disabled. The development run's average cost projects USD 1.24.
At 4,000 input and 1,024 output tokens per case, standard rates project USD 4.30.
The planning budget is USD 10 in grant compute. The SDK submits this as one
server-side evaluation, so the planning estimate is not a server spend cap.
[Model pricing](https://openrouter.ai/google/gemini-3-flash-preview)

```bash
uv run --locked --extra dev --with screamingface==0.1.12 python scripts/run_mmmu_validation.py \
  experiments/mmmu-validation-gemini-flash-single-pass-2026-11-13.toml \
  experiments/results/mmmu-validation-gemini-flash-single-pass-2026-11-13
```

Sign in with the grant account if ScreamingFace opens a browser tab. The script
verifies the hosted benchmark revision and case count before evaluating. It
exports the full report, compiled recipe, and a summary with the run and
capture IDs. The dependency versions are locked in `uv.lock`.

To reuse an Access session across runs, get a Cloudflare application token in
your terminal and pass it to the SDK in the environment:

```bash
export SCREAMINGFACE_ACCESS_TOKEN="$(cloudflared access token -app=https://fusion.screamingface.ai)"
```

Use the grant account if `cloudflared` prompts for sign-in. The SDK can reuse
the token until it expires. Run `unset SCREAMINGFACE_ACCESS_TOKEN` to clear it
from the shell when finished.

## Attempt on 13 November 2026

The hosted engine accepted the 847-case evaluation after a capacity delay.
The first connection loss recovered and provider calls continued. After a
later connection loss, the SDK returned `run_result_lost`. Its local recovery
index listed no report. The final score, charged amount, and completeness of
the requested capture remain unknown.

The event log contains 826 distinct provider spans, all for Gemini 3 Flash
Preview through OpenRouter and all marked cache bypass. Of these, 807 ended
with `stop` and 19 with `length`. The observed calls used 1,126,746 input
tokens and 225,781 output tokens. Standard public rates put that observed
usage at about USD 1.24. This estimate covers the recorded calls only.
[Attempt summary](results/mmmu-validation-gemini-flash-single-pass-2026-11-13/summary.json)
· [Provider events](results/mmmu-validation-gemini-flash-single-pass-2026-11-13/events.jsonl)
· [SDK error](results/mmmu-validation-gemini-flash-single-pass-2026-11-13/error.json)

Check whether ScreamingFace can retrieve the report and capture for this
attempt before starting another full evaluation. To retry after the status is
resolved, use the same configuration and a new output directory.
