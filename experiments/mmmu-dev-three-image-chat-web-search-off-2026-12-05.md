# Three MMMU views through the chat route with web search off

[Configuration](mmmu-dev-three-image-chat-web-search-off-2026-12-05.toml) ·
[Script](../scripts/run_chat_probe.py) ·
[Attempt 1](results/mmmu-dev-three-image-chat-web-search-off-2026-12-05/attempt-1.json) ·
[Attempt 2](results/mmmu-dev-three-image-chat-web-search-off-2026-12-05/attempt-2.json) ·
[Attempt 3](results/mmmu-dev-three-image-chat-web-search-off-2026-12-05/attempt-3.json) ·
[Previous probe](mmmu-dev-three-image-chat-probe-2026-12-05.md)

The previous probe delivered three views of MMMU `dev_Art_2` to Gemini 3 Flash
Preview through the SDK chat route, but the call most likely searched the
web. The engine's chat guide turns search off with `web_search=false` on the
model, and SDK 0.1.19 refuses that parameter
([ScreamingFace/screamingface#2272](https://github.com/ScreamingFace/screamingface/issues/2272)).

This probe repeats the previous call with one change: the model carries
`web_search=False`. It runs on an SDK built from a fork branch that accepts
`False` for that parameter and still refuses `True`. The branch is based on
upstream `main` at `a513de1e0cbfc21d37ae20d94b8c1154d62e2520`. Image bytes,
prompt, model, temperature, output cap, cache and retry settings match the
previous probe.

Search is off if the answer cites no web pages, the prompt token count drops
to about 3,500 (three images and the text), and the reported cost falls to
about the token cost. The budget is at most three calls, about $0.005 each, under a $0.03
planning budget.

## Result

**Attempt 1 lost the connection.** After sign-in, the SDK sent the 155,940-byte
request. After 92.8 seconds it raised `ExecutionError` with code
`inference_outcome_unknown`: the connection to the engine failed after the call
was sent, so the call may have been charged. No answer, usage or trace ID was
recorded. The probe did not capture the error's trace ID, and the script now
records it. The view digests matched the previous probe.

Because one dropped connection does not tell a transient failure from an effect
of `web_search=false`, the budget allows one manual repeat as attempt 2.

**Attempt 2 failed the same way.** It raised `inference_outcome_unknown` after
93.1 seconds, caused by `RemoteProtocolError: peer closed connection without
sending complete message body (incomplete chunked read)`. Trace:
`1e37bee7a8474109193962e7ac34cfb6`. No answer or usage arrived.

A control with released SDK 0.1.19 and `web_search=false` in URL4 text failed
the same way, so the patch is not the cause; see
[the control](mmmu-dev-three-image-chat-url4-web-search-off-2026-12-05.md).
An [isolation series](mmmu-dev-chat-web-search-off-isolation-2026-12-05.md)
then showed the failures were transient.

**Attempt 3 answered without searching.** The patched SDK compiled
`web_search=false` into the model recipe, and the call returned in
4.7 seconds with finish reason `stop` (trace
`6d99a6796b2be07e2d3adc76e5c3a68a`). The model reported three images,
described each in order with the expected face counts and backgrounds, and
answered B, the MMMU gold answer. The answer cites no web pages.

| | Search at route default ([first probe](mmmu-dev-three-image-chat-probe-2026-12-05.md)) | `web_search=False` (attempt 3) |
| --- | ---: | ---: |
| Prompt tokens | 5,720 | 3,431 |
| Completion tokens | 420 | 256 |
| Cited web pages | 2 | 0 |
| Cost reported by the engine | $0.01112 | $0.00197095 |
| Wall time | 8.2 s | 4.7 s |

The prompt token count matches three images and the text, and the cost
matches the token cost at Flash list prices. Search was off.

Spend: attempt 3 cost $0.00197095. Attempts 1 and 2 reported no usage and
may have been charged.

The fix is proposed upstream as
[ScreamingFace/screamingface#2274](https://github.com/ScreamingFace/screamingface/pull/2274).

## Reproduce

The calls were made with a scratch script that is now consolidated into
[`scripts/run_chat_probe.py`](../scripts/run_chat_probe.py). It regenerates the
recorded view digests and prompt text from the pinned MMMU revision. The SDK
comes from fork commit `35a8a32d51dd5f48ca3dd5ac104e272ad438fa3d` of
[ScreamingFace/screamingface#2274](https://github.com/ScreamingFace/screamingface/pull/2274).
Installing it from a git URL fails in the package's build hook
([ScreamingFace/screamingface#2275](https://github.com/ScreamingFace/screamingface/issues/2275)),
so use a local checkout of that commit:

```bash
uv run --with-editable PATH_TO_CHECKOUT/packages/screamingface python -u scripts/run_chat_probe.py experiments/mmmu-dev-three-image-chat-web-search-off-2026-12-05.toml OUTPUT_DIR
```
