# Candidate second model families through the chat route

[Configuration](mmmu-dev-second-family-probe-2026-12-05.toml) ·
[Script](../scripts/run_chat_probe.py) ·
[Records](results/mmmu-dev-second-family-probe-2026-12-05/)

The study must repeat its main comparisons on a second VLM family. The
engine's model catalogue lists 157 models but neither input modalities nor
prices. This probe sends one image call to each of five candidates from other
families, to see which receive the image, follow the answer format, and what
one call costs.

Each candidate got the same request: MMMU `dev_Art_2`, its image at 1,024 px
(the original view of the [chat probes](mmmu-dev-three-image-chat-probe-2026-12-05.md)),
and the instruction to count the attached images, describe each face, and
answer with `ANSWER: X`. The image is one picture holding two portraits side
by side. Calls used `web_search=false`, temperature 0.7, at most 4,096 output
tokens, no cache and no retries. The gold answer is B.

## Results

| Model | Sees the image | Answer | Prompt / completion tokens | Cost |
| --- | --- | --- | ---: | ---: |
| `anthropic/claude-haiku-4.5` | Yes, two portraits described | D | 773 / 206 | $0.00180 |
| `qwen/qwen3.8-flash` | Yes, two portraits described | A | 661 / 1,374 | $0.00074 |
| `meta-llama/llama-4-scout` | Yes, two portraits described | B | 1,412 / 118 | $0.00018 |
| `mistralai/ministral-14b-2512` | Yes, two portraits described | D, written as `**Answer:** D` | 781 / 224 | $0.00020 |
| `openai/gpt-5-mini` | — | `internal_error` | — | — |

For comparison, Gemini 3 Flash Preview cost about $0.0022 per call in the
[answer bank pilot](mmmu-dev-gemini-flash-answer-bank-2026-12-05.md#pilot).

Every model that answered described both portraits, so the inline image
reached it. All four counted two images where one was attached, reading the
side-by-side picture as two. Only Llama 4 Scout answered B. One question says
nothing about accuracy; it shows the format each model uses. Ministral wrote
`**Answer:** D`, which the bank's answer pattern `\bANSWER:\s*([A-J])\b`
does not match, so a run with it would need a check of its answer format first.

**GPT-5-mini rejects `temperature`.** The same text-only call answered without
`temperature` and failed with `internal_error` with `temperature=0.7`, although
the catalogue lists `temperature` as supported. Reported as
[ScreamingFace/screamingface#2276](https://github.com/ScreamingFace/screamingface/issues/2276).
Sampling it would need its default temperature, which differs from the other
models' setting.

Spend: $0.00329 for the four answered calls and $0.00014 for the text-only
check. The two failed calls reported no usage.

## Reproduce

```bash
uv run python -u scripts/run_chat_probe.py experiments/mmmu-dev-second-family-probe-2026-12-05.toml OUTPUT_DIR
```
