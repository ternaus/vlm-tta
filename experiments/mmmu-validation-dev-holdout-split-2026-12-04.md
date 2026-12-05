# Development and held-out parts of MMMU validation

[Configuration](mmmu-validation-dev-holdout-split-2026-12-04.toml) ·
[Case assignment](results/mmmu-validation-dev-holdout-split-2026-12-04/cases.csv) ·
[Split script](../scripts/make_validation_split.py)

MMMU `dev` has 141 image-bearing multiple-choice questions and about 23
single-pass errors. That is too few to choose a view policy or audit error
types. One third of the hosted validation benchmark therefore joins MMMU `dev`
for policy development. The remaining 565 questions stay untouched until the
policies are frozen and are the only cases used for the final method
comparison. This protocol change still needs agreement from the OpenMined
research lead.

No model calls were made. The split uses only published baseline outputs and
public dataset metadata.

## Split rule

- **Cases.** All 847 questions of `inspect-mmmu_multiple_choice` at revision
  `5b008891134ef4c1`, identified by hosted case ID.
- **Strata.** MMMU subject crossed with the outcome of the published four-call
  same-image vote: unanimous and correct, unanimous and wrong, or split votes.
  The outcome strata keep the share of hard cases equal across parts.
- **Allocation.** 282 development cases, the integer part of 847 / 3. Each
  stratum gets its proportional share rounded by the largest-remainder rule,
  so every stratum is within one case of one third. Within a stratum, cases are
  ordered by SHA-256 of `seed:case_id` with the seed
  `mmmu-validation-dev-holdout-split-2026-12-04`.
- **Subjects.** The hosted cases carry no subject field. Subjects come from
  the Hugging Face dataset viewer for `MMMU/MMMU` revision
  `876ce5cb130f7f7e290ce4d9984357737d4db5cf`, keeping multiple-choice rows in
  subject and row order. The script fails unless the row count and every
  case's image count match the hosted inputs. The first or last 60 question
  characters appear in the hosted prompt for 844 of 847 cases; the three exceptions are wording
  edits in Art Theory, such as "the figure" becoming "the figure on the left".
  Two hosted gold answers differ from that revision (cases 123 and 301), so
  scoring always uses the hosted grader.

## Result

| Part | Cases | Unanimous correct | Unanimous wrong | Split votes | Four-call vote | Single pass |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Development | 282 | 228 | 22 | 32 | 86.52% | 84.40% |
| Held out | 565 | 450 | 51 | 64 | 86.02% | 83.19% |

Both parts cover all 30 subjects. Multi-image questions fall 16 to
development and 26 to held out. The SHA-256 of the case assignment is
`083cdbb38ab466001177f6f8ad548ba451270755c6835b3a10c32d3eda0d43c6`.
Recomputing the allocation from the saved metadata reproduces every
assignment.

Source base `bed7937bc6ddf4dcac4f2da026b92ca63dba2e4e`, script SHA-256
`4019c23f60c96521bc9172120afe949d46525c910c030a5ad9a0c92ac6a41865`, lockfile
SHA-256 `78d6fa90a8f9475db6c3b0aa23fc4a291be4718429b78b98b19e2dc51c34999f`.
The dataset viewer API rate-limits repeated runs (HTTP 429); the saved case
file records its metadata so the allocation can be checked offline.

## Benchmark revision changed

On 5 December 2026 the grant account's engine served
`inspect-mmmu_multiple_choice` at revision `c537e4e84ccb4d32`, still with 847
cases. The split and both published baselines use `5b008891134ef4c1`.

A $0 replay of a public `c537e4e84ccb4d32` capture (pinned cache
`0f076140-36cd-4696-9c7a-b905827ed88d`, reproduction recording off) returned
the case inputs. Against our single-pass report, all 847 case IDs and prompt
texts match. Image hashes match except cases 121 and 132, the same re-encoded
PNG that already differed between our two runs on the old revision. Gold
answers recoverable from correct responses in both runs (688 cases) never
conflict. The split applies to the new revision unchanged.

## Use

- Error audits, view design, trigger rules, and generation settings use
  MMMU `dev` and the 282 development cases.
- Held-out cases are not inspected case by case and are not run with any
  candidate policy before it is frozen.
- The published full-validation baselines remain valid. Final comparisons
  rescore them on the 565 held-out cases from their saved per-case results.
