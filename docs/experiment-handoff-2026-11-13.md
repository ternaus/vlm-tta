# VLM TTA handoff · 13 November 2026

The single-pass development baseline is complete. Gemini 3 Flash Preview answered **118 of 141 questions correctly (83.69%)** on the image-bearing multiple-choice portion of MMMU `dev`. The run cost **$0.206994** and took **11 min 2 s** after data preparation and sign-in. The next grant milestone is to publish a baseline through ScreamingFace by **Friday, November 20, 2026**. The internal checkpoint is November 19 at 09:00 Asia/Tokyo.

## Completed development run

| Metric | Result |
| --- | ---: |
| Questions / images | 141 / 149 |
| Valid option letters | 138/141 |
| Correct among valid option letters | 118/138 (85.51%) |
| Truncations before a valid option letter | 3/141 (2.13%) |
| Request failures / cache hits | 0 / 0 |
| Input / output tokens | 178,746 / 39,207 |
| Client latency per request, median / p95 | 10.87 / 22.58 s |
| Provider latency per request, median / p95 | 2.86 / 6.14 s |

The nine excluded development questions are open-ended. Every included question had one Gemini provider call. Twenty answers with a valid option letter disagreed with MMMU's key. The scorer counts the three truncated responses as incorrect in the overall score. The truncated cases were `dev_Electronics_5`, `dev_Materials_1`, and `dev_Mechanical_Engineering_3`.

- **Model and runtime.** `openrouter/google/gemini-3-flash-preview` via the hosted engine at `https://fusion.screamingface.ai`. ScreamingFace SDK 0.1.12, one authenticated client, up to four concurrent requests, temperature 0, `max_tokens=1024`, web search disabled, and response-cache reuse disabled. Earlier three-question probes used 256 tokens first, then reran the two truncated cases at 1024.
- **Dataset.** `MMMU/MMMU` at revision `876ce5cb130f7f7e290ce4d9984357737d4db5cf`. Read the `dev` Parquet shard for each of the 30 subjects and kept every multiple-choice row with an image. [Pinned dataset](https://huggingface.co/datasets/MMMU/MMMU/tree/876ce5cb130f7f7e290ce4d9984357737d4db5cf)
- **Inputs and scoring.** The standalone URL4 request carried images as inline JPEGs in a multimodal message. It preserved image and option order. The local scorer took the last `ANSWER: X` match whose extracted letter was an available option. The 7,000-byte encoded query ceiling used for the run forced resizing of 147 images. The smallest transmitted long edge was 56 pixels. The measured accuracy applies to those inputs.
- **Authentication.** The SDK stores the Cloudflare Access token in process memory. Keep discovery, evaluation and follow-up checks inside one live client to reuse the login.

## Artifacts

The completed run is archived outside this repository. Files share the prefix `mmmu-dev-single-pass-gemini-flash-full-2026-11-13`.

| Suffix | Contents |
| --- | --- |
| `.md` | Run record, method, and results |
| `.toml` | Model, dependency versions, generation and image settings |
| `-cases.json` | 141 case IDs and gold letters, image dimensions and transmitted image hashes |
| `.jsonl` | Raw responses, trace IDs, usage, finish reasons, and timings |
| `-summary.json` | Verified aggregate metrics |

The exploratory scripts were not committed. `fetch.py` downloads the pinned public shards. `run.py prepare` builds requests. `run.py run` starts paid inference. `summarize.py` recomputes the metrics. The scripts use the SDK's lower-level URL4 transport for standalone `dev` inputs. The existing validation benchmark can use the public SDK evaluation API.

## Resume from here

1. Prepare a named single-pass configuration for `inspect-mmmu_multiple_choice`, revision `5b008891134ef4c1`, with all **847 questions**. The grant account has read the hosted benchmark card and the connections endpoint reported OpenRouter connected. The hosted benchmark supplies its own images and scorer. Record the final model settings before evaluating. [Hosted benchmark](https://fusion.screamingface.ai/v1/benchmarks/inspect-mmmu_multiple_choice) · [Public leaderboard](https://leaderboard.screamingface.ai/benchmark.html?id=inspect-mmmu_multiple_choice)
2. Run the fixed configuration with `client.evaluate(..., capture=True)`. Check case coverage, cost, and capture completeness before submitting the resulting candidate and recording the leaderboard link. The validation run and leaderboard submission are still pending. [ScreamingFace submission guide](https://docs.screamingface.ai/sf-client/guides/leaderboards)
3. Confirm the study protocol with the program in parallel. The program confirmed the baseline deadline. The proposed use of MMMU `dev` for tuning and the hosted `validation` split for held-out evaluation still needs agreement. The Week 2 terms call for publishing a baseline using ScreamingFace. The requirement to evaluate against agreed models and benchmarks appears under Week 6. [Grant commitments](grant-commitments.md)
4. Build the second promised baseline using repeated calls on the same input and majority vote. Use the same evaluation cases and document the handling of ties, invalid responses and cache reuse. The first deadline requires at least one published baseline. The broader comparison is described in [grant commitments](grant-commitments.md) and [research protocol](research.md).
