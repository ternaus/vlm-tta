# Same-session control: the compiled chat model with web search at its default

[Configuration](mmmu-dev-three-image-chat-url4-web-search-default-2026-12-05.toml) ·
[Script](../scripts/run_chat_probe.py) ·
[Probe record](results/mmmu-dev-three-image-chat-url4-web-search-default-2026-12-05/result.json) ·
[Control with web search off](mmmu-dev-three-image-chat-url4-web-search-off-2026-12-05.md)

Three chat calls with `web_search=false` lost their connection after about
93 seconds. This control repeats the same call without the parameter, in the
same session: released SDK 0.1.19, the compiled model text that the engine
returned in the [first chat probe](mmmu-dev-three-image-chat-probe-2026-12-05.md),
the same three views and prompt. The budget is one call, about $0.01.

## Result

The call answered in 39.6 seconds (trace `f6e5ee01a0cbe93e8398c5a34c674fa0`).
It reported three images, described each in order, and answered B, the MMMU
gold answer. It searched again: the answer cites three web pages, and usage
was 6,045 prompt tokens and 435 completion tokens for $0.0113275.

A later [isolation series](mmmu-dev-chat-web-search-off-isolation-2026-12-05.md)
could not reproduce the lost connections with `web_search=false`, so they were
transient rather than caused by the parameter.

## Reproduce

The calls were made with scratch scripts that are now consolidated into
[`scripts/run_chat_probe.py`](../scripts/run_chat_probe.py). It regenerates the
recorded view digests and prompt text from the pinned MMMU revision. The chat
route needs SDK 0.1.19, which the repository pins:

```bash
uv run python -u scripts/run_chat_probe.py experiments/mmmu-dev-three-image-chat-url4-web-search-default-2026-12-05.toml OUTPUT_DIR
```
