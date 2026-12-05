# Released SDK, URL4 model text with web search off

[Configuration](mmmu-dev-three-image-chat-url4-web-search-off-2026-12-05.toml) ·
[Script](../scripts/run_chat_probe.py) ·
[Probe record](results/mmmu-dev-three-image-chat-url4-web-search-off-2026-12-05/result.json) ·
[Patched SDK attempts](mmmu-dev-three-image-chat-web-search-off-2026-12-05.md)

Two calls with a patched SDK that accepts `sf.Model(params={"web_search": False})`
lost their connection after about 93 seconds. That SDK is built from
upstream `main`, which is newer than the released SDK 0.1.19. This control
separates the patch from the engine's handling of `web_search=false`.

It uses released SDK 0.1.19 and passes the model as URL4 text, which the SDK
accepts with any parameters. The text is the compiled model that the engine
returned in the [first chat probe](mmmu-dev-three-image-chat-probe-2026-12-05.md),
with `web_search=false` added as its first parameter. Images, prompt, cache
and retry settings match that probe. The budget is one call, about $0.01.

## Result

**The call lost its connection in the same way.** After 92.3 seconds the SDK
raised `ExecutionError` with code `inference_outcome_unknown`. The cause was
`RemoteProtocolError: peer closed connection without sending complete message
body (incomplete chunked read)`, with trace `8fd247d353309aa54def6e724d6e9499`.
No answer or usage arrived, and the call may have been charged.

The patched SDK is therefore not the cause. A
[same-session control](mmmu-dev-three-image-chat-url4-web-search-default-2026-12-05.md)
without `web_search=false` answered. A later
[isolation series](mmmu-dev-chat-web-search-off-isolation-2026-12-05.md)
then repeated this exact call, and it answered in 5.1 seconds without
searching. The three lost connections were transient.

## Reproduce

The calls were made with scratch scripts that are now consolidated into
[`scripts/run_chat_probe.py`](../scripts/run_chat_probe.py). It regenerates the
recorded view digests and prompt text from the pinned MMMU revision. The chat
route needs SDK 0.1.19, which the repository pins:

```bash
uv run python -u scripts/run_chat_probe.py experiments/mmmu-dev-three-image-chat-url4-web-search-off-2026-12-05.toml OUTPUT_DIR
```
