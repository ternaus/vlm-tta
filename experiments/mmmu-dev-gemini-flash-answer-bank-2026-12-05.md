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

## Results

Pending.
