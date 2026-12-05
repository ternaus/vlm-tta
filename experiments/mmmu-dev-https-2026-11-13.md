# Run MMMU dev through ScreamingFace with HTTPS JSON

This run tests how image resolution affects Gemini 3 Flash Preview accuracy on
the same 141 multiple-choice questions and 149 images used by the
[original single-pass control](../docs/experiment-handoff-2026-11-13.md). It
preserves the prompt, scoring rule, image and option order, and JPEG encoder.
Each arm caps the longest side at its configured size without upscaling.

| Arm | Configuration | Largest HTTPS JSON |
| --- | --- | ---: |
| 512 px | [512 px](mmmu-dev-gemini-flash-512px-2026-11-13.toml) | 116,674 bytes |
| 1024 px | [1024 px](mmmu-dev-gemini-flash-1024px-2026-11-13.toml) | 239,532 bytes |

The runner serves the pinned question and image bytes as JSON. The `url4`
expression contains its HTTPS address. The server binds to loopback and serves
only registered, randomly prefixed paths. It does not publish the correct
answer, a directory listing, or local files. The script records each case ID,
JSON and image hashes, model settings, raw answer, run and trace IDs, usage,
cache status and latency. The links expire when the tunnel closes. Recreate
inputs from the pinned dataset and use the saved hashes to verify the bytes.

Install `cloudflared` and start a [Quick Tunnel](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)
in a separate terminal:

```bash
cloudflared tunnel --no-autoupdate --protocol http2 --url http://127.0.0.1:8765
```

Then run from the repository root. Pass the HTTPS origin printed by the tunnel.
Keep both terminals open until the run ends. Sign in with your grant account
when the SDK opens the browser. A process with a valid
`SCREAMINGFACE_ACCESS_TOKEN` can use the SDK's token configuration instead.

```bash
uv run --locked --extra dev --with screamingface==0.1.12 python scripts/run_mmmu_https.py \
  --shards /tmp/mmmu-dev-shards --download \
  --public-url https://YOUR-TUNNEL.trycloudflare.com \
  --output /tmp/mmmu-https-results --budget-usd 2
```

Pass `--probe-only` to stop after `dev_Art_Theory_4` at 1024 px. The probe must
observe the engine's HTTPS fetch, one uncached model call, a valid answer, and a
reported cost. The full run submits the 512 px arm before the 1024 px arm. A
successful probe stays in `probe.json` and is not counted in either arm. To
resume, reuse the output directory and omit `--download` if the shards already
exist. Completed results are checked against their inputs and settings before
reuse. Stop the tunnel when the run ends.

With a successful probe, the first execution schedules 283 model calls. The
original control's price per question projects USD 0.42. At 4,000 input and
1,024 output tokens per request and standard prices, the estimate is USD 1.44.
The runner stops scheduling once reported spending reaches USD 2. Up to four
calls can already be in flight. [Model pricing](https://openrouter.ai/google/gemini-3-flash-preview)

Compare correct answers over all 141 questions, valid-answer coverage,
truncation, cases improved or worsened, reported cost, cache use, and latency.
The ScreamingFace SDK retries starts that the service explicitly refuses before
admission. The script does not replay ambiguous failures automatically.

## Hosted probe result

On 13 November 2026 the client downloaded the 239,532-byte JSON intact from
the temporary HTTPS origin. After reporting capacity delays, the grant engine
returned `resolution_failed` for `dev_Art_Theory_4`. The origin saw no download
from the run and the SDK emitted no provider spans or usage. The SDK did not
return a trace ID. These observations identify a failure before a confirmed
model call. They do not identify the engine's network policy or the exact cause.

The probe took 1,332 seconds including the wait for admission. The 512 px and
1024 px arms did not start. The temporary tunnel was closed. Use a new output
directory to repeat a failed probe. [Raw probe record](results/mmmu-dev-https-probe-2026-11-13.json)
