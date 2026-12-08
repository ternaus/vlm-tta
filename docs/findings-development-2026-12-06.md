# Findings on the development questions, for the paper

Status on 2026-12-07. Every number comes from the 423 development questions
(the 422 that Haiku answered in full for its view results) and selects no
policy for the held-out questions. Each claim links to the experiment that
supports it.

## What the evidence supports

**1. Choosing among image views does not pay on MMMU, for two model families.**
The original view is never beaten by a resolution variant, a fixed crop, a
crop of the full-resolution source, a margin-trimmed crop, or a crop of the
region the model picked. Each single-call difference is smaller than its
interval.

| Single call, against one original call | Gemini 3 Flash (423 questions) | Claude Haiku 4.5 (422 questions) |
| --- | ---: | ---: |
| Reduced to 512 px | −0.24 pp (−1.36, +0.95) | −1.07 pp (−3.08, +0.95) |
| Center crop | −0.18 pp (−1.54, +1.12) | +1.18 pp (−0.83, +3.20) |
| Two end tiles | −1.30 pp (−2.66, +0.12) | −0.95 pp (−3.02, +1.07) |
| Trimmed margins | +0.00 pp (−1.12, +1.12) | not run |
| Model-chosen region | −0.12 pp (−1.60, +1.30) | not run |

Sources: [Gemini bank](../experiments/mmmu-dev-gemini-flash-answer-bank-2026-12-05.md),
[Haiku bank](../experiments/mmmu-dev-claude-haiku-answer-bank-2026-12-06.md),
[crops](../experiments/mmmu-dev-gemini-flash-crops-2026-12-06.md).

**2. At equal calls, views lose to repeated answers on the unchanged image.**
A vote with one call per view scores 0.30 points below four original calls on
Gemini (−1.29, +0.67) and 0.09 points below on Haiku (−1.53, +1.33), and costs
28% and 7% more. Escalating through views until two answers agree scores 0.35
and 0.07 points below escalating through original samples.

**3. Stopping at two agreeing answers is the useful adaptive policy.** Calling
the original until two answers agree matches the four-call vote and spends 52%
of its cost on Gemini (2.07 calls) and 56% on Haiku (2.19 calls). The gain over
one call is 0.89 points on Gemini (+0.24, +1.60) and 1.01 on Haiku (−0.12,
+2.19). The hosted-benchmark replay with the same policy gives the same
52% ([vote budget](../experiments/mmmu-validation-dev-vote-budget-2026-12-05.md)).
A third family, Qwen4 Max, leaves almost nothing to gain: four calls add 0.12
points (−0.35, +0.59), and stopping at two agreeing answers matches them at 54%
of their cost ([Qwen bank](../experiments/mmmu-dev-qwen4-max-answer-bank-2026-12-07.md)).

**4. More source pixels do not reach the answer.** On the 91 questions whose
image the benchmark shrank to 1,024 px, tiles cut from the full-resolution
source score 75.82%, the same as tiles of the shrunk copy, and the whole
source scores 77.20% against 77.47% for the original
([source tiles](../experiments/mmmu-dev-gemini-flash-source-tiles-2026-12-06.md)).
Gemini bills the same image tokens at 512 px and at 1,024 px, and the
sources of up to 2,930 px cost no more prompt tokens than the 1,024 px copies,
so it spends a fixed budget per image.

**5. Views change answers but no rule here chooses the right one.** At least
one of the four original samples is correct on 89.60% of Gemini questions and
one of all 16 calls on 92.20%; Haiku gives 80.09% and 88.63%. The gap is the
most a selector could add: 2.6 and 8.5 points. Voting, escalation and the
three crop policies reach none of it.

**6. Votes leave the shared errors, and views reach few of them.** On 32 of
423 Gemini questions (7.6%) all four original samples agree on a wrong
letter. On 5 of those 32, at least one sample of another view is correct.

**7. The image decides a quarter of the answers, and the unanimous errors are
mostly not perception errors.** Without the image Gemini answers 61.0% of the
development questions correctly against 86.1% with it; on 112 questions (26%)
the image decides, and on 9 it misleads. Of 32 questions wrong in all four
original samples, a review rated 18 as faulty or debatable keys or questions, 8
as knowledge errors, 3 as reasoning errors and 3 as perception errors, and none
as fixable by a zoom
([blind run and error review](../experiments/mmmu-dev-gemini-flash-blind-2026-12-06.md)).
The reviewers were Claude agents that saw the key, so the 18 is a claim to
check by hand.

**8. A cross-model vote helps only between comparably strong models, and only
a little.** Gemini with Haiku, 16 points weaker, never beats Gemini alone
([two-model replay](../experiments/mmmu-dev-cross-model-vote-2026-12-07.md)),
and one call each to Qwen, Gemini and Haiku scores 1.07 points below three Qwen
calls (−2.32, +0.17). Calling Qwen and Gemini alternately until two answers
agree scores 88.71%, 0.77 points above Qwen alone under the same rule (+0.03,
+1.60) at 2.11 calls
([three-model replay](../experiments/mmmu-dev-three-model-vote-2026-12-07.md)).
That margin is the best of 24 unadjusted policies with the tie order chosen on
the same questions, so it needs the held-out set.

## Limits to state in the paper

- **Resolution of the test.** With 423 questions the intervals are about ±1.2
  points on Gemini and ±2 on Haiku. On Gemini the data rules out a view gain
  above about 1.5 points; on Haiku the center crop's interval reaches +3.2.
  Smaller gains stay possible on both. On the 91 shrunk questions the
  intervals are about ±3 points.
- **Noise floor.** Identical input with different seeds differs by 0.26
  points on the 376 questions where trimming added no crop.
- **Tie breaking and order.** Votes break ties by view order, original first.
  The replay averages over every ordering of recorded samples.
- **Model fidelity.** Gemini's chat-route answers match the hosted benchmark
  protocol (85.8% against 85.73% on the 282 validation questions). Haiku has
  no hosted reference.
- **Samples are independent calls.** Haiku rejects `seed`, so its samples
  differ by temperature alone.
- **Benchmark scope.** One benchmark, multiple choice, two families for the
  views and three for the votes. A claim
  about visual TTA in general needs another benchmark where detail matters,
  such as document or chart reading.

## How to frame the contribution

The grant accepts an honest negative result, and the data supports a precise
one: on MMMU, the budget that buys accuracy is repeated answers on the
unchanged image with agreement-based stopping, and image views add cost without
accuracy. The paper can state three claims with their evidence: views do not
beat the original, views do not beat samples at equal cost, and agreement
stopping halves the cost of voting. Claim 5 gives the headroom and the target
for later work.

## Before the paper

1. **Review the 18 suspect keys by hand**, then report the benchmark's own
   error rate. Some of the 18 may be key faults that no method can fix.
2. **Test a selector against the oracle gap.** The 2.6 and 8.5 point gaps need
   a rule from confidence, answer length or model self-report; the bank holds
   every reply to try one.
3. **Run the held-out 565 under the
   [frozen protocol](../experiments/mmmu-heldout-comparison-2026-12-07.md).** It
   waits for OpenMined to agree to the split. It can confirm differences of
   about 1 to 2.5 points, larger than most seen here.
4. **Add a detail-dependent benchmark.** The blind run and the error review
   point the same way: MMMU questions seldom depend on small regions, which
   may explain why crops do not help. V* Bench, HR-Bench, ChartQA or DocVQA
   test whether views help where detail decides the answer.
