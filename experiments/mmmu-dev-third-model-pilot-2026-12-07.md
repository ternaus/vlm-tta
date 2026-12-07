# Pilot for a third model

[Configuration](mmmu-dev-third-model-pilot-2026-12-07.toml) ·
[Runner](../scripts/run_answer_bank.py) ·
[Analysis](../scripts/analyze_pilot.py) ·
[Summary](results/mmmu-dev-third-model-pilot-2026-12-07/summary.json)

The [two-model vote](mmmu-dev-cross-model-vote-2026-12-07.md) could not test the
proposal's cross-model ensemble fairly: Claude Haiku 4.5 is 16 points weaker
than Gemini 3 Flash Preview, and two models cannot form a majority. This pilot
looks for a third model from another family that is about as accurate as Gemini.

**Hypothesis.** At least one candidate matches Gemini's accuracy within the
pilot's resolution and can be run through the same route with the same
parameters.

## Method

- **Questions.** 100 of the 423 development questions, the first 100 by SHA-256
  of `seed:id`.
- **Calls.** One original-view call per question and candidate, with the bank's
  prompt and images, web search off, caching off, `max_tokens` 8192.
- **Parameters.** `temperature=0.7` and a seed, as for Gemini, except that the
  two GPT models reject `temperature` through this route and keep their default.
- **Comparison.** Gemini's four banked samples on the same questions. A vote
  with a candidate averages over the bank samples that could have joined it. A
  three-way split goes to Gemini. Intervals are paired 95% bootstrap over
  questions (10,000 resamples, seed 20261205).

SDK 0.1.19, engine `https://fusion.screamingface.ai`, run on 2026-12-07 on top
of revision `f8d6a7f` plus the sampling and candidate options added for this
pilot. Models are the OpenRouter identifiers in the configuration.

## Results

| Candidate | Answered | Accuracy | Gemini, same questions | Difference (95% CI), pp | Cost per call | Median seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen4 Max | 100 | 87.0% | 86.2% | +0.8 (−3.0, +4.8) | $0.0025 | 21.3 |
| GPT-6.1 Terra | 100 | 86.0% | 86.2% | −0.2 (−4.2, +4.0) | $0.0011 | 7.9 |
| GPT-6 Luna | 100 | 85.0% | 86.2% | −1.2 (−7.8, +5.2) | $0.0002 | 25.8 |
| Grok 4.3 | 100 | 76.0% | 86.2% | −10.2 (−18.5, −2.2) | $0.0026 | 12.4 |
| Kimi K2.6 | 87 | 87.4% | 87.4% | +0.0 (−5.7, +5.7) | $0.0083 | 17.2 |
| Grok 4.7 | 85 | 87.1% | 88.2% | −1.2 (−7.1, +4.7) | $0.0104 | 19.7 |
| GLM 5.4 | 89 | 85.4% | 88.5% | −3.1 (−9.3, +2.5) | $0.0054 | 10.5 |

| Candidate | Agrees with Gemini | Gemini or candidate correct | `Gemini, Haiku, candidate` over three Gemini, pp |
| --- | ---: | ---: | ---: |
| Qwen4 Max | 91.0% | 91.0% | +1.1 (−1.8, +4.6) |
| GPT-6.1 Terra | 92.2% | 92.0% | −0.9 (−3.9, +1.7) |
| GPT-6 Luna | 84.0% | 94.0% | +0.1 (−3.2, +3.8) |
| Grok 4.3 | 77.0% | 92.0% | −4.7 (−10.3, +0.6) |

"Gemini or candidate correct" counts a question when any Gemini sample or the
candidate's answer is right.

**Six candidates are not distinguishable from Gemini; Grok 4.3 is 10 points
lower.** 100 questions cannot separate the six: their intervals span four to
seven points either way. Two GLM 5.4 replies named no answer letter and count
as wrong.

**No vote is distinguishably better than Gemini alone.** The pilot chooses a
member for a full bank; it does not show that an ensemble helps.

**Three candidates lose questions to a time limit.** The route closes a
connection after about 91 seconds, whatever the client timeout (240 s here):
118 of 826 attempts ended this way, and the longest successful call took 88.8 s.
After retries, GLM 5.4, Grok 4.7 and Kimi K2.6 still lack 11 to 15 answers.
Their rows cover only the answered questions, which are probably the easier
ones, as Gemini's higher score on them suggests. Reported as
[ScreamingFace/screamingface#2304](https://github.com/ScreamingFace/screamingface/issues/2304).

## Choice

**Use Qwen4 Max as the third model.** It is level with Gemini, accepts the same
temperature and seed, and answered all 100 questions. A full bank of four
original-view samples is 1,692 calls, about $4.20.

- GPT-6.1 Terra is the alternative: under half the price, nearly three times as
  fast and no call cut off, but its sampling temperature cannot be set to match.
- GPT-6 Luna errs least like Gemini (84% agreement) at a twelfth of Qwen's
  price, with the same temperature caveat.
- Qwen4 Max also hit the time limit (9 of 109 attempts), so a full bank needs
  reruns to fill gaps.

## Usage

826 attempts, 661 answered. The engine reported $2.72 for the answered calls and
$0.02 for the one-question parameter probes; failed attempts report no cost.
Caching was off.

Every attempt, one `calls.jsonl` per candidate, is in the
[release asset](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/mmmu-dev-third-model-pilot-2026-12-07-calls.tar.gz)
(SHA-256 `ccc21941eb66fca7d42a0dcffc1b29bafeac44ab378bce675174cbc096ce1a9f`).

## Reproduce

```bash
uv run --locked python -m scripts.run_answer_bank run experiments/mmmu-dev-third-model-pilot-2026-12-07.toml OUTPUT_DIR/qwen4-max --candidate qwen4-max
```

```bash
uv run --locked python -m scripts.analyze_pilot experiments/mmmu-dev-third-model-pilot-2026-12-07.toml experiments/results/mmmu-dev-third-model-pilot-2026-12-07 OUTPUT_DIR/summary.json
```

The first command needs a ScreamingFace sign-in and makes paid calls; repeat it
for each candidate. The second reads the committed call tables.
