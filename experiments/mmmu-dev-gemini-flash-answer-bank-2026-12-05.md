# Answer bank: four views × four samples on the development questions

[Configuration](mmmu-dev-gemini-flash-answer-bank-2026-12-05.toml) ·
[Script](../scripts/run_answer_bank.py) ·
[Vote budget analysis](mmmu-validation-dev-vote-budget-2026-12-05.md) ·
[Split](mmmu-validation-dev-holdout-split-2026-12-04.md) ·
[Chat-route probe](mmmu-dev-three-image-chat-web-search-off-2026-12-05.md)

Same-image voting on the development questions adds 0.9 points over one call,
and on 7.8% of them all four samples agree on a wrong answer
([analysis](mmmu-validation-dev-vote-budget-2026-12-05.md)). This experiment
records whether different views of the image change those answers, and at what
cost.

It records four independent answers to each of four views of every development
question. Every call is independent, so one table supports every policy that
selects among these calls. Without further calls, it answers:

- **One call per view.** Does any single view beat the original?
- **Same-image voting.** A vote over the four original-view samples, with the same transport and settings as the views.
- **Fixed-view TTA.** A vote over one sample of each view, against a four-sample same-image vote of matching cost.
- **Disagreement-triggered TTA.** Start with the original and add views only when answers disagree, up to four calls.
- **Ceilings.** How often any sample or any view is correct.

Policies are compared at measured cost, not call count, because detail views
send more image tokens. Policies are chosen on these questions and frozen
before any held-out question is called.

## Questions

All 141 image-bearing multiple-choice questions of MMMU `dev` (revision
`876ce5cb130f7f7e290ce4d9984357737d4db5cf`) and the 282 development questions
of the hosted validation benchmark (revision `5b008891134ef4c1`, dataset
revision `171b0ef74cd1704464e6940860968009d8cdd59a`). The run fails unless the
423 sorted IDs hash to the configured SHA-256.

The question text is the hosted benchmark's Inspect Evals prompt. It matches
the hosted text for all 847 validation questions. The images are the hosted
benchmark's: the source bytes when the image fits in 1,024 px, otherwise a
1,024 px PNG thumbnail. For validation, 733 of 928 images match the hosted
bytes. The other 195 are thumbnails whose PNG encoding differs from the
hosted copy.

## Views

Every view starts from the benchmark images, keeps all images in question
order, and adds no rotation, reflection or color change.

| View | Images sent |
| --- | --- |
| `original` | The benchmark images unchanged. |
| `reduced` | Each image fitted within 512 px, Lanczos, PNG. |
| `center` | The originals, then for each image a labelled center crop spanning 60% of its width and height. |
| `tiles` | The originals, then for each image two labelled tiles spanning 60% of its long side at either end. |

A text part before each crop names its source image, for example
`Detail of <image 1>: the left 60% of its long side.`

## Calls

- **Route.** ScreamingFace SDK 0.1.19 `AsyncClient.chat.completions.create`. The images travel as inline `data:` URIs.
- **Model text.** `/openrouter/google/gemini-3-flash-preview` with `web_search=false`, temperature 0.7, at most 4,096 output tokens, and `seed` set to the sample number 0–3. The model prompt is the published vote's.
- **Cache and retries.** Response caching off. The SDK does not retry; the runner tries a failed call up to three times in all and keeps every attempt.
- **Order.** Calls run in a seeded pseudo-random order, eight at a time, so time-dependent failures and latency spread across views.
- **Scoring.** The last `ANSWER: X` in the reply, against the MMMU gold letter.

That is 423 × 4 × 4 = 6,768 calls. At the vote run's $0.0015 per original-view
call, and up to three times the image tokens for the detail views, the
estimate is $15–30. The budget is $40; the runner stops making calls once the
reported spend reaches it.

## Pilot

Three questions ran all 16 calls each, eight at a time:

- `dev_Art_Theory_3`, two images, whose `tiles` request is the largest in the bank at 6.3 MB;
- `validation_Materials_22`, the median `tiles` request at 200 KB;
- `dev_Art_2`, the question of the earlier chat-route probes.

All 48 calls answered with finish reason `stop` and a valid letter, with no
failed attempt. They cost $0.1040958, or $0.0022 per call. Each call took 27–74
seconds from send to reply, against about 5 seconds for the single calls of
the earlier probes. The 48 calls finished in 260 seconds, 5.4 seconds per call.
At that rate the bank takes about 10 hours, so the run uses 16 concurrent calls.

The runner then gained three safeguards against an outage spending every
attempt:

- an expired sign-in stops the run;
- 16 failures in a row stop the run;
- a retry waits 20 seconds times the attempt number.

The attempt limit counts the attempts of one run, so a rerun tries the calls
that are still missing. The [pilot records](results/mmmu-dev-gemini-flash-answer-bank-2026-12-05-pilot/calls.csv)
are kept apart from the bank.

## Run

The bank ran on 5 December 2026 from 13:38 to 15:17 UTC, 16 calls at a time.
All 6,768 calls answered with finish reason `stop` and a valid letter. Three
attempts lost their connection after about 92 seconds
(`inference_outcome_unknown`, the failure seen in the
[earlier probes](mmmu-dev-chat-web-search-off-isolation-2026-12-05.md)); their
retries answered. The engine reported **$12.91015150** for the answered calls;
the three lost attempts reported no usage and may have been charged. The median
call took 10.7 seconds and the 95th percentile 33.3 seconds.

| View | Calls | Mean prompt tokens | Mean completion tokens | Reported cost |
| --- | ---: | ---: | ---: | ---: |
| `original` | 1,692 | 1,359 | 274 | $2.52 |
| `reduced` | 1,692 | 1,358 | 270 | $2.51 |
| `center` | 1,692 | 2,565 | 276 | $3.49 |
| `tiles` | 1,692 | 3,770 | 278 | $4.39 |

Gemini charges the same image tokens at 512 and 1,024 px, so `reduced` saves
nothing.

The [call table](results/mmmu-dev-gemini-flash-answer-bank-2026-12-05/calls.csv)
has one row per answered call. The full record of every attempt, with replies,
image digests and trace IDs, is a
[release asset](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/mmmu-dev-gemini-flash-answer-bank-2026-12-05-calls.jsonl)
(SHA-256 `5bec44e17b99c2b49b7fcd313ab554a9402a3538a87691465d5db62702333019`).

## Results

[`scripts/analyze_answer_bank.py`](../scripts/analyze_answer_bank.py) replays
every policy over all recorded samples it could have drawn. Votes break ties by
view order, original first. Intervals are paired 95% bootstrap intervals over
questions (10,000 resamples, seed 20261205). The
[summary](results/mmmu-dev-gemini-flash-answer-bank-2026-12-05/summary.json)
holds all 37 policies.

| Policy | Accuracy | Calls | Cost per question | Gain over one original call (95% CI) |
| --- | ---: | ---: | ---: | ---: |
| One original call | 86.05% | 1.00 | $0.00149 | — |
| One `reduced` call | 85.82% | 1.00 | $0.00148 | −0.24 pp (−1.36, +0.95) |
| One `center` call | 85.87% | 1.00 | $0.00206 | −0.18 pp (−1.54, +1.12) |
| One `tiles` call | 84.75% | 1.00 | $0.00259 | −1.30 pp (−2.66, +0.12) |
| Four original calls, vote | 86.94% | 4.00 | $0.00597 | +0.89 pp (+0.24, +1.60) |
| Original until two agree | 86.94% | 2.07 | $0.00313 | +0.89 pp (+0.24, +1.60) |
| One call per view, vote | 86.64% | 4.00 | $0.00763 | +0.59 pp (−0.18, +1.42) |
| Original, then reduced, center, tiles until two agree | 86.59% | 2.08 | $0.00317 | +0.54 pp (−0.37, +1.46) |
| Four `tiles` calls, vote | 85.52% | 4.00 | $0.01037 | −0.53 pp (−2.01, +0.95) |

**No view beats the original, and visual diversity does not beat resampling.**
At matched calls, one call per view scores 0.30 points below four original
calls (95% CI −1.29 to +0.67) and costs 28% more. Escalating through other
views instead of more original samples scores 0.35 points lower (−1.45 to
+0.72) at the same cost. Tiles alone are the worst single view.

**Stopping once two original answers agree is the cheapest way to the best
accuracy.** It matches the four-call vote at 52% of its cost, as in the
[replay of the hosted vote](mmmu-validation-dev-vote-budget-2026-12-05.md).

**The views do diversify the answers.** At least one of the four original
samples is correct on 89.60% of questions; at least one of all 16 calls is
correct on 92.20%. Voting over the views does not turn that diversity into
accuracy.

**The chat route reproduces the hosted protocol.** On the 282 validation
questions, one original call scores 85.8%; one call of the hosted four-call
vote scored 85.73% on the same questions.

### Where views might help

| Questions | Count | One original call | Original until agreement | One `tiles` call | One call per view, vote |
| --- | ---: | ---: | ---: | ---: | ---: |
| One image | 403 | 86.6% | 87.5% | 85.3% | 87.2% |
| Several images | 20 | 75.0% | 75.0% | 73.8% | 76.4% |
| Source within 1,024 px | 332 | 88.4% | 89.0% | 87.2% | 89.2% |
| Source larger than 1,024 px | 91 | 77.5% | 79.4% | 75.8% | 77.1% |

Questions whose source image the benchmark shrank to 1,024 px are 11 points
harder. Every view here is cut from that 1,024 px copy, so a tile magnifies
pixels that are already lost. Tiles cut from the full-resolution source would
add information the model has not seen. That is a different input protocol
(see [the research description](../docs/research.md#preserve-the-question-while-changing-the-view))
and a separate experiment.

These results are on the development questions and select no policy for the
held-out questions yet.

## Reproduce

```bash
uv run --locked python -u -m scripts.run_answer_bank run experiments/mmmu-dev-gemini-flash-answer-bank-2026-12-05.toml OUTPUT_DIR
uv run --locked python -m scripts.analyze_answer_bank experiments/mmmu-dev-gemini-flash-answer-bank-2026-12-05.toml OUTPUT_DIR/calls.csv OUTPUT_DIR/summary.json
```

A rerun into the same directory resumes the missing calls. The runner needs
the Cloudflare Access sign-in of the grant account. Source base
`ac6534f`; runner as committed in `4eb8f46`, with trace IDs moved from the
call table to the full record afterwards.
