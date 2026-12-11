# Cropping to the useful part of the image

[Configuration](mmmu-dev-gemini-flash-crops-2026-12-06.toml) ·
[Script](../scripts/run_answer_bank.py) ·
[Views](../scripts/views.py) ·
[Answer bank](mmmu-dev-gemini-flash-answer-bank-2026-12-05.md) ·
[Results](results/mmmu-dev-gemini-flash-crops-2026-12-06/)

The [answer bank](mmmu-dev-gemini-flash-answer-bank-2026-12-05.md) tried
fixed crops: the center and the two ends of an image. Fixed crops cut what
the question may need. This experiment crops to the useful part instead, in two
ways: by removing empty margins, and by asking the model where the answer lies.

**Hypothesis.** Showing the useful part of the image, after the whole image,
raises accuracy over the original view.

## Questions and views

The 423 development questions of the bank. Both views cut from the source
images, which hold at least the benchmark's pixels, and add at most one crop
per image after the benchmark images, labelled with its source image. A crop
is dropped when it keeps 85% of the image or more, since it would repeat the
image.

| View | Crop |
| --- | --- |
| `trimmed` | The box of pixels that differ from the corner background color by more than 12 per channel (transparency over white), plus a 3% margin. Deterministic. |
| `localized` | A first call, with the benchmark images and the question without its answer format, asks for one box per image on Gemini's 0 to 1,000 grid, `[ymin, xmin, ymax, xmax]`. The crop is that box plus a 3% margin; several boxes of one image merge into their union. The answer call then sees the images and the crop. |

Crops are fitted within 2,048 px and requests within 6 MB, as in the
[source-tiles experiment](mmmu-dev-gemini-flash-source-tiles-2026-12-06.md).
The localization call has its own seed per sample, so the four samples of a
question locate independently. Its cost is part of the sample's cost. The
bank's `original` view, four samples per question, is the baseline.

**How often a crop exists.** The trimming adds a crop on 47 of 423 questions
(188 of 1,692 calls); the other 376 questions send the original input, which
makes `trimmed` on them a repeat of `original` with different seeds. The
model's boxes produced a crop in 992 of 1,692 calls. In 35 calls the reply held
no valid box, and in 665 the box kept 85% of the image or more.

## Pilot

Three questions ran at both views: `dev_Art_2`, `dev_Agriculture_3` and
`validation_Materials_22`. All 24 calls answered. The pilot showed two reply
shapes the first parser dropped, a bare JSON object instead of a list and
two boxes for one image, which the parser now reads and merges.

## Run

6 December 2026, 12:10 to 13:50 UTC, 16 calls at a time, together with the
[source-tiles experiment](mmmu-dev-gemini-flash-source-tiles-2026-12-06.md).
All 3,384 calls answered with finish reason `stop` and a valid letter. The
route answered 164 attempts with 429 `overloaded` and 6 with `internal_error`;
retries and one resume filled every call. The engine reported
**$7.14407550** for the answered calls, and $0.0241 more for the localization
calls of 31 attempts whose answer call then failed.

| View | Calls | Mean prompt tokens | Mean completion tokens | Reported cost | Median seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| `trimmed` | 1,692 | 1,497 | 275 | $2.64 | 17.4 |
| `localized` | 1,692 | 2,062 | 277 | $4.51, of which $1.36 locating | 33.8 |

The [call table](results/mmmu-dev-gemini-flash-crops-2026-12-06/calls.csv)
has one row per answered call, with the number of crops and the localization
cost. The full record of every attempt, with the boxes and the localization
replies, is a
[release asset](https://github.com/ternaus/vlm-tta/releases/download/experiment-artifacts/mmmu-dev-gemini-flash-crops-2026-12-06-calls.jsonl)
(SHA-256 `1f498d2bb18692dd9a6eac4367f86e91903fe6f87b80bc47daf2debe37011bbf`).

## Results

On all 423 questions, with paired 95% bootstrap intervals over questions
(10,000 resamples, seed 20261205). Gains are over one original call. The
[summary](results/mmmu-dev-gemini-flash-crops-2026-12-06/summary.json) holds
all 21 policies.

| Policy | Accuracy | Calls | Cost per question | Gain over one original call |
| --- | ---: | ---: | ---: | ---: |
| One original call | 86.05% | 1.00 | $0.00149 | — |
| One `trimmed` call | 86.05% | 1.00 | $0.00156 | +0.00 pp (−1.12, +1.12) |
| One `localized` call | 85.93% | 1.00 | $0.00266 | −0.12 pp (−1.60, +1.30) |
| Four original calls, vote | 86.94% | 4.00 | $0.00597 | +0.89 pp (+0.24, +1.60) |
| Four `trimmed` calls, vote | 86.52% | 4.00 | $0.00624 | +0.47 pp (−0.89, +1.77) |
| Four `localized` calls, vote | 87.12% | 4.00 | $0.01065 | +1.06 pp (−0.59, +2.78) |
| Original until two agree | 86.94% | 2.07 | $0.00313 | +0.89 pp (+0.24, +1.60) |
| One call per view, vote | 86.63% | 3.00 | $0.00571 | +0.58 pp (−0.16, +1.33) |
| Original, then `trimmed`, `localized` until two agree | 86.63% | 2.07 | $0.00327 | +0.58 pp (−0.16, +1.33) |

**The hypothesis fails.** Neither crop beats the original: `trimmed` ties it
and `localized` is 0.12 points below, both well inside the interval. The
vote of one call per view scores 0.07 points below three original calls
(−1.02 to +0.85) and costs 27% more. Four `localized` calls reach the highest
accuracy, 87.12%, but cost 78% more than four original calls for a 0.18-point
difference, and escalating through the crops scores 0.31 points below
escalating through the original (−1.36 to +0.68).

**Where a crop exists.** Splitting by whether the view added a crop:

| Questions | Count | One original call | One `trimmed` call | One `localized` call |
| --- | ---: | ---: | ---: | ---: |
| `trimmed` added a crop | 47 | 87.2% | 89.4% | 86.2% |
| `trimmed` added none | 376 | 85.9% | 85.6% | 85.9% |
| `localized` added a crop in some sample | 293 | 84.9% | 85.0% | 84.8% |
| `localized` added none | 130 | 88.7% | 88.5% | 88.5% |

On the 376 questions where `trimmed` sends the original input, it scores 0.26
points below the original: that is the difference two seeds give for
identical input. On the 47 where it crops, it scores 2.1 points
above, which is one question in 47 and inside that noise. The model's own crops do not help on average where
they exist: 84.8% against 84.9%.

**Questions the benchmark shrank.** On the 91 whose source is larger than 1,024
px, one original call scores 77.5%, `trimmed` 77.2% and `localized` 75.5%.

The ceiling at least one of four samples is correct is 89.60% for the
original, 90.78% for `trimmed`, 89.83% for `localized`, and 92.67% over all
twelve calls. Crops change some answers, but no rule here picks the right one.

These results are on development questions and select no policy for the
held-out questions.

## Known defect

Found on 2026-12-10: 32 of the 1,692 `localized` calls had a box numbered as image 0, which the parser then
rejected. A rejected box sends no crop, so those calls saw the original alone. This is at most 1.9% of the view's
calls. The recorded results are unchanged; the parser now accepts image 0 when a question has one image.

## Reproduce

```bash
uv run --locked python -u -m scripts.run_answer_bank run experiments/mmmu-dev-gemini-flash-crops-2026-12-06.toml OUTPUT_DIR
uv run --locked python -m scripts.analyze_answer_bank experiments/mmmu-dev-gemini-flash-crops-2026-12-06.toml OUTPUT_DIR/calls.csv OUTPUT_DIR/summary.json \
  --extra-table experiments/results/mmmu-dev-gemini-flash-answer-bank-2026-12-05/calls.csv \
  --views original,trimmed,localized
```

A rerun into the same directory resumes the missing calls. The runner needs
the Cloudflare Access sign-in of the grant account. Source revision
`a40568f`.
