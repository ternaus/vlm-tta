# Which chat calls with web search off lose their connection

[Configuration](mmmu-dev-chat-web-search-off-isolation-2026-12-05.toml) ·
[Script](../scripts/run_chat_probe.py) ·
[Records](results/mmmu-dev-chat-web-search-off-isolation-2026-12-05/)

Three chat calls that set `web_search=false` lost their connection after
92–93 seconds: two with a patched SDK and one
[control on released SDK 0.1.19](mmmu-dev-three-image-chat-url4-web-search-off-2026-12-05.md).
A [same-session control](mmmu-dev-three-image-chat-url4-web-search-default-2026-12-05.md)
without the parameter answered. This series varies one request feature at a
time to find the trigger. All calls use released SDK 0.1.19, URL4 model text,
Gemini 3 Flash Preview at temperature 0, cache off and no retries. One sign-in
served the whole series through a reused Access token.

## Result

The failure did not reproduce. Every call answered in 2–7 seconds, including
an exact repeat of the failing control. The three lost connections were a
transient engine or network failure between the first chat probe and this
series, not an effect of `web_search=false`.

| Call | `web_search` | Images | Prompt | Recipe metadata | Prompt tokens | Cost, USD | Seconds |
| --- | --- | ---: | --- | --- | ---: | ---: | ---: |
| Text only | false | 0 | one line | no | 11 | 0.0000085 | 2.1 |
| Text only | route default | 0 | one line | no | 2,824 | 0.008415 | 3.2 |
| One image | false | 1 | short | no | 1,123 | 0.0005915 | 2.8 |
| Three images | false | 3 | short | no | 3,343 | 0.0017105 | 3.9 |
| One image | false | 1 | full | no | 1,198 | 0.0011 | 6.7 |
| Three images | false | 3 | full | no | 3,418 | 0.002441 | 4.7 |
| Compiled prompt, no metadata | false | 3 | full | no | 3,431 | 0.0024835 | 5.5 |
| Compiled, text only | false | 0 | short | yes | 32 | 0.000085 | 2.7 |
| Compiled, one image | false | 1 | short | yes | 1,136 | 0.000607 | 3.2 |
| Exact repeat of the failing control | false | 3 | full | yes | 3,431 | 0.00195295 | 5.1 |

"Recipe metadata" is the `_sf_recipe` binding that the SDK compiles into a
model recipe. "Compiled prompt" is the engine's default instruction,
`Answer the request accurately and completely. Follow every instruction and
formatting constraint in the request.`

Default web search is the main cost of a short chat call. The one-line text
call used 2,824 prompt tokens and $0.0084 with search, against 11 tokens and
$0.0000085 without it.

A first attempt at the text calls omitted the `q=($input)` binding, so the
model received no input. Both calls returned `internal_error` in about
1.4 seconds with no usage. That attempt is kept as
`attempt-1-no-input-binding.json`.

Spend for the series: $0.0194 as reported by the engine.

## Reproduce

The calls were made with scratch scripts that are now consolidated into
[`scripts/run_chat_probe.py`](../scripts/run_chat_probe.py). It regenerates the
recorded view digests and prompt text from the pinned MMMU revision. The chat
route needs SDK 0.1.19, which the repository pins. The configuration lists
the ten calls that answered. The script sends the two text-only calls as one
text part, where the original sent a plain string message:

```bash
uv run python -u scripts/run_chat_probe.py experiments/mmmu-dev-chat-web-search-off-isolation-2026-12-05.toml OUTPUT_DIR
```
