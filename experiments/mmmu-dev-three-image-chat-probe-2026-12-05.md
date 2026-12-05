# Three MMMU views through the SDK chat route

[Configuration](mmmu-dev-three-image-chat-probe-2026-12-05.toml) ·
[Script](../scripts/run_chat_probe.py) ·
[Probe record](results/mmmu-dev-three-image-chat-probe-2026-12-05/result.json) ·
[Previous probe](mmmu-dev-three-image-grant-probe-2026-11-17.md)

The 17 November probes could not deliver more than one image to Gemini on the
grant engine. A scoped blob upload timed out, and a URL4 request with HTTPS
attachments returned HTTP 502. Since then ScreamingFace released engine 2.2.0
with image parts built from URL4 attachments
([#1588](https://github.com/ScreamingFace/screamingface/pull/1588)) and SDK
0.1.19 with an OpenAI-style chat route, `client.chat.completions.create`. The
engine's chat route accepts user messages whose image parts are `data:` URIs,
with an 8 MB body limit.

This probe sends the same three views of MMMU `dev_Art_2` as the 17 November
probe: the original and two overlapping tiles. They go as three inline JPEG
`image_url` parts followed by the same instruction text, in one chat call with
response caching off and no retries. The view bytes match the 17 November
digests, which required Pillow's `optimize=True` JPEG encoding. The earlier
configuration did not record that setting.

The model must report the number of images and describe each in order. The
original shows two complete faces. The left tile shows one face against red,
and the right tile shows one face against yellow and blue-gray. Correct
descriptions show that all three images reached the model.

Differences from the 17 November probe:

- SDK 0.1.19 instead of 0.1.12, used from a separate environment. The
  repository lock still pins 0.1.12.
- Chat route with inline `data:` images instead of a URL4 recipe with blob or
  HTTPS attachments.
- No `web_search=false` parameter. SDK 0.1.19 reserves it for benchmark
  execution and refuses it as a model parameter. The chat call names the
  gateway model without a web plugin.

The budget is one Gemini 3 Flash Preview call. About 3,500 input tokens and at
most 1,024 output tokens cost roughly $0.005, under the $0.03 planning budget.

## Result

Run on 5 December 2026 with SDK 0.1.19, Pillow 13.0.0 and pyarrow 26.0.1.
Sign-in used the Cloudflare Access CLI flow in a separate browser profile.

**All three images reached the model.** The request body was 155,940 bytes.
One call returned status `answered` and finish reason `stop` after 8.2 seconds,
with trace `bc88c372978ea54da1995362bca2657a`. The model reported three
images and described each in order:

| Image | Faces reported | Description |
| --- | ---: | --- |
| Original | 2 | Left face on red, green top, pearl necklace. Right face on a yellow curved shape and dark teal wall, purple strapless dress |
| Left tile | 1 | Red background, yellow-green straps, pearl necklace |
| Right tile | 1 | Yellow curved surface, dark grey-green wall, purple strapless garment |

It answered B, which matches the MMMU gold answer for `dev_Art_2`.

Two observations affect how this route can be used in experiments:

- **Web search was probably on.** The answer cites two external web pages
  as markdown links. Usage was 5,720 prompt tokens and 420 completion tokens,
  about 2,200 prompt tokens more than three images (about 1,100 tokens each)
  and the text account for. The engine reported $0.01112 against a token cost
  of about $0.0041 at Flash list prices. The SDK projection carries no
  annotations, so the trace would have to confirm a search step. The
  engine's chat guide states that search is on by default for OpenRouter
  routes and is turned off with `web_search=false` on the model. Until a
  chat call can disable web search, this route does not meet the protocol
  of the published baselines, which run with `web_search=false`.
- **The engine adds its own instruction.** The returned recipe wraps the
  model with `Answer the request accurately and completely. Follow every
  instruction and formatting constraint in the request.` Benchmark runs use
  the recipe's own prompt instead.

Spend: one paid call, $0.01112 as reported by the engine, within the $0.03
budget. No retries, cache disabled. The engine version string is not exposed
by the SDK client.

Follow-up upstream:
[ScreamingFace/screamingface#2272](https://github.com/ScreamingFace/screamingface/issues/2272)
reports that `sf.Model` refuses `web_search=false`, which the engine's chat
guide names as the way to turn search off.
[ScreamingFace/screamingface#2273](https://github.com/ScreamingFace/screamingface/issues/2273)
asks for per-case image views in benchmark runs, so TTA can be graded by the
hosted grader without web search.
[ScreamingFace/screamingface#2274](https://github.com/ScreamingFace/screamingface/pull/2274)
proposes the SDK fix for #2272. With it, the same request ran without search;
see [the web-search-off probe](mmmu-dev-three-image-chat-web-search-off-2026-12-05.md).

## Reproduce

The calls were made with scratch scripts that are now consolidated into
[`scripts/run_chat_probe.py`](../scripts/run_chat_probe.py). It regenerates the
recorded view digests and prompt text from the pinned MMMU revision. The chat
route needs SDK 0.1.19, which the repository pins:

```bash
uv run python -u scripts/run_chat_probe.py experiments/mmmu-dev-three-image-chat-probe-2026-12-05.toml OUTPUT_DIR
```
