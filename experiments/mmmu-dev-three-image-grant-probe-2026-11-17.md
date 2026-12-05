# One-case grant transport check for three MMMU images

[Configuration](mmmu-dev-three-image-grant-probe-2026-11-17.toml) ·
[Upstream connector PR](https://github.com/ScreamingFace/screamingface/pull/1588)

The probe tests whether the grant-hosted ScreamingFace engine can send the
original view and two overlapping tiles from MMMU `dev_Art_2` to Gemini 3 Flash
Preview. It uses the pinned MMMU `dev` Parquet data and the planned TTA image
preprocessing. The full view is 1024 × 497 pixels. Each tile is 614 × 497
pixels, anchored to one end of the long axis. The three JPEGs total 116,426
bytes. The probe uploads them to the engine's run-scoped blob store, checks
the returned sizes and digests, then sends the three references in one URL4
request with response caching disabled.

The model is asked to count and describe each received image before answering
the MMMU question. The full view has two complete faces. The left tile has
one complete face against red, and the right tile has one complete face
against yellow and blue-gray. Reporting the attachments in order serves as
the behavioral check. The plan allows one Gemini call with a 1024-token
output cap and a $0.03 grant-credit budget. Accuracy on this one question is
outside the evaluation of TTA.

## Result

The hosted OpenAPI schema advertises the scoped blob upload route. The
authenticated upload of the 53,851-byte original returned no HTTP response
within 20 seconds. No receipt or SHA-256 acknowledgment was available and
the probe stopped before submitting the model request.
[Probe record](results/mmmu-dev-three-image-grant-probe-2026-11-17/result.json)

A separate authenticated read from the scoped blob endpoint also timed out
after 10 seconds. This distinguishes the failure from a missing upload
route. The follow-up used [native HTTPS attachments](mmmu-dev-three-image-grant-probe-https-2026-11-17.md).
