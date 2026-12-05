# Gemini 3 Flash Preview on MMMU validation from GCP

[Configuration](mmmu-validation-gemini-flash-gcp-2026-11-14.toml) · [Previous attempt](mmmu-validation-gemini-flash-single-pass-2026-11-13.md)

The retry tests whether running the ScreamingFace client on a cloud VM lets it
complete the same 847-case evaluation and receive a complete capture. The model,
prompt, benchmark revision, image preprocessing, scorer, and cache settings
match the previous attempt. The VM runs the client only. The grant's hosted
ScreamingFace engine runs inference.

The previous 826 observed calls project about USD 1.27 for 847 calls and
approximately 45 minutes of inference, plus the engine queue. The CPU client
runs on an on-demand e2-small in us-central1-a. Its three-hour VM runtime limit
bounds compute charges to about USD 0.05 before disk and networking.
[Compute Engine pricing](https://cloud.google.com/products/compute/pricing/general-purpose?hl=en)

To reproduce, use the locked dependencies and the
[validation runner](../scripts/run_mmmu_validation.py). Supply a valid grant
Cloudflare Access application token as `SCREAMINGFACE_ACCESS_TOKEN` to the
process environment. Get the token on a trusted machine with
`cloudflared access login https://fusion.screamingface.ai` and
`cloudflared access token -app=https://fusion.screamingface.ai`. Pass it
through an encrypted channel, keeping it out of command arguments and logs.

```bash
uv sync --locked --extra dev
uv run --locked --extra dev --with screamingface==0.1.12 python -u scripts/run_mmmu_validation.py \
  experiments/mmmu-validation-gemini-flash-gcp-2026-11-14.toml results
```

This attempt runs as a systemd service, independent of SSH. The bootstrap
passed the token over IAP SSH, used a mode-600 file in RAM for handoff, and
removed that file before Python started. Compute Engine stops the VM after
three hours and retains the boot disk for artifact recovery. The service has
a two-hour runtime limit.

On completion, verify the report contains 847 cases, coverage is 1.0, and
the capture is complete. Preserve the exported report, compiled recipe,
summary, provider event log, and any error or partial report. The script
records accuracy, token usage, cost, cache hits, and capture identifiers.

The VM is `vlm-tta-mmmu-val-20261114` in the `albumentations` GCP project.
The installed environment uses Ubuntu 24.04, CPython 3.12.3, uv 0.13.8, and
ScreamingFace 0.1.12. The runner SHA-256 is
`3b53e9e8e823e3acee66aa9a4f7fc1e0d4d87c14d68773acb68a710e1b192480` and the
lockfile SHA-256 is
`78d6fa90a8f9475db6c3b0aa23fc4a291be4718429b78b98b19e2dc51c34999f`.
[VM in Compute Engine](https://console.cloud.google.com/compute/instancesDetail/zones/us-central1-a/instances/vlm-tta-mmmu-val-20261114?project=albumentations)

## Launch status

The grant token passed a read-only benchmark check from the VM. At 07:00 JST
on 14 November, the service submitted the full evaluation with capture enabled.
At 07:37 JST the service remained active after the monitoring SSH session
disconnected. ScreamingFace had reported a capacity wait, and no provider
calls had reached the local event log. The final report was still pending.

To check the service and retrieve the report, connect via IAP:

```bash
gcloud compute ssh vlm-tta-mmmu-val-20261114 \
  --project=albumentations --zone=us-central1-a --tunnel-through-iap \
  --command='systemctl is-active vlm-tta-mmmu-validation; wc -l ~/vlm-tta-20261114/results/events.jsonl; ls -lh ~/vlm-tta-20261114/results'
```

After the service exits, copy the result directory before removing the VM:

```bash
gcloud compute scp --recurse vlm-tta-mmmu-val-20261114:vlm-tta-20261114/results \
  experiments/results/mmmu-validation-gemini-flash-gcp-2026-11-14 \
  --project=albumentations --zone=us-central1-a --tunnel-through-iap
```

## Retry launched

The first VM service reached its configured two-hour service timeout while
ScreamingFace was still reporting runner capacity. It had no provider events.
No model calls were recorded.

I stopped the same VM, extended its automatic stop to eight hours from its
restart, and launched a fresh service with a six-hour runtime limit. The
previous files remain under `results`; the retry writes to
`results-attempt-2`. At 00:38 UTC on 14 November, the new service was active
and had submitted all 847 cases, with no provider events yet. A local heartbeat
checks its state every 20 minutes. The total GCP compute exposure for the
extended VM is capped at approximately USD 0.13 plus storage and networking.
