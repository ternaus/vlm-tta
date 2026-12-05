# Four same-image samples with voting on MMMU validation

[Run configuration](mmmu-validation-gemini-flash-same-image-vote-2026-11-17.toml) ·
[Published single-pass baseline](mmmu-validation-gemini-flash-gcp-2026-11-15.md)

This experiment measures the accuracy and cost of four fresh Gemini 3 Flash
Preview calls on identical images and text. It uses all 847 multiple-choice
questions in ScreamingFace's MMMU validation revision `5b008891134ef4c1`, including
the hosted images and original prompt. Each call uses temperature 0.7 and an
output limit of 4096 tokens, as in the planned paired TTA pilot. The historical
single-pass baseline used temperature 0 and a 1024-token limit. The four-call
report preserves the individual responses for a later comparison at matched
settings.

ScreamingFace fans out with seeds 0, 1, 2, and 3. It bypasses response caching and
chooses the most common extracted letter. Each response contributes its last
case-insensitive `ANSWER: X` match from the engine's 1,024-character regex
window. The extractor matched the scorer's parsed letters on all 847 archived
single-pass responses. A response without a match contributes no vote. Ties go
to the earliest member holding a tied letter. The unchanged hosted Inspect
scorer grades the winning response. A case without any vote yields an
abstention and contributes zero to all-case accuracy.

The full run schedules 3,388 model calls. Matching the single-pass token mix
would cost $5.04. At the same input volume and with every call reaching 4096
output tokens, the model's standard rates imply $43.94 before retries. Plan for
$50 of grant credits, including the two-case smoke run. The smoke run uses the
same configuration except for a fixed subset and verifies the four branches,
bypassed cache, and hosted grading before the full run.
[OpenRouter pricing](https://openrouter.ai/google/gemini-3-flash-preview)

The runner uses ScreamingFace 0.1.12 and the project lockfile. It saves the
submitted configuration, run ID, compiled URL4 recipe, provider events,
capture metadata, and full report.

```bash
uv run --locked --extra dev --with screamingface==0.1.12 python -u scripts/run_mmmu_validation.py \
  experiments/mmmu-validation-gemini-flash-same-image-vote-2026-11-17.toml \
  experiments/results/mmmu-validation-gemini-flash-same-image-vote-2026-11-17
```

The checkout is based on `55bb44e1a5e494356c62790dd4ef81a59c6c8f1d`. The
full-run runner SHA-256 is `91fcd743a117c5151d952f2e7d5e9cf94dec801890c37511f3d4ca40d955ac73`.
The lockfile SHA-256 is `78d6fa90a8f9475db6c3b0aa23fc4a291be4718429b78b98b19e2dc51c34999f`.

## Technical smoke run

The [two-case report](results/mmmu-validation-gemini-flash-same-image-vote-2026-11-17-smoke/report.json)
contains four distinct, cache-bypassed model operations for each of cases 1
and 2, followed by one deterministic vote. Capture is complete. The eight
calls cost $0.016921 and the run lasted 11.1 seconds. The event stream emits
one aggregate provider span per case for this fusion. Count provider calls
from the per-member operation accounting in the report. The smoke-run runner
SHA-256 is `3291441f8bcc4da8a6bbab6ff50ca01ec07377ea5cd77716cb7f4b2c9e8eb6b3`.
The subsequent runner changed the progress label to report spans.

## Full run on the local client

ScreamingFace started the evaluation on November 17, 2026 at 02:31:27 UTC.
The [start record](results/mmmu-validation-gemini-flash-same-image-vote-2026-11-17/started.json)
contains the Engine run ID. The client writes the
[compiled recipe](results/mmmu-validation-gemini-flash-same-image-vote-2026-11-17/recipe.url4)
and provider events while the run is active.

The event stream stopped at 03:11:18 UTC with 564 aggregate provider spans.
The SDK exhausted its WebSocket reconnect attempts and returned
`websocket_disconnected`. The SDK's stop request also failed. The log records
3,007,790 input tokens and 570,627 output tokens, approximately $3.22 at public
rates. This covers observed events only. The SDK received neither a report
nor a capture ID. Its saved-report index contains only the smoke run, and the
authenticated lookup by Engine run ID returned HTTP 404. The run has no usable
case answers or accuracy.
[Error record](results/mmmu-validation-gemini-flash-same-image-vote-2026-11-17/error.json) ·
[Server-driven runs tracking issue](https://github.com/ScreamingFace/screamingface/issues/1758) ·
[Draft upstream PR](https://github.com/ScreamingFace/screamingface/pull/1759)
