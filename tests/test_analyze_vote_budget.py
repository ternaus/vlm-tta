from __future__ import annotations

import pytest
from scripts.analyze_vote_budget import (
    Call,
    Case,
    extract,
    first_agreement,
    fixed,
    pair_then_all,
    paired_interval,
    replay,
    subset_vote,
    vote,
)


def case(answers: str, gold: str = "A") -> Case:
    return Case("1", gold, tuple(Call(answer.strip(), 0.001 * (index + 1)) for index, answer in enumerate(answers)))


@pytest.mark.parametrize(
    ("answers", "expected"),
    [(["B", "A", "A"], "A"), (["B", "A", "A", "B"], "B"), (["", "C"], "C"), (["", ""], "")],
)
def test_vote_breaks_ties_by_earliest_answer(answers: list[str], expected: str) -> None:
    assert vote(answers) == expected


@pytest.mark.parametrize(
    ("answers", "first", "pair"),
    [("AABC", 2, 2), ("ABAC", 3, 4), ("ABCD", 4, 4), ("  AB", 4, 4)],
)
def test_counts_calls_used_by_each_stopping_rule(answers: str, first: int, pair: int) -> None:
    letters = [letter.strip() for letter in answers]

    assert (first_agreement(letters), pair_then_all(letters)) == (first, pair)


def test_single_call_accuracy_is_the_share_of_correct_calls() -> None:
    outcome = subset_vote(case("AABB"), 1)

    assert (outcome.accuracy, outcome.calls) == (0.5, 1)
    assert outcome.cost == pytest.approx(0.0025)


def test_replaying_every_call_matches_the_full_vote() -> None:
    recorded = case("BAAB")

    assert replay(recorded, fixed(4)) == subset_vote(recorded, 4)


def test_adaptive_replay_averages_calls_over_orders() -> None:
    outcome = replay(case("AAAB"), first_agreement)

    # The 12 orders with B among the first two calls need a third call.
    assert outcome.calls == pytest.approx((12 * 2 + 12 * 3) / 24)
    assert outcome.accuracy == 1


def test_interval_of_a_constant_difference_is_that_constant() -> None:
    assert paired_interval([0.5] * 10, samples=200, seed=1) == (0.5, 0.5)


def report_with(output: str) -> dict[str, object]:
    accounting = {"usage": {"cost_usd": "0.001", "input_tokens": 1, "output_tokens": 2}, "provider_latency_ms": 3}
    operations = [{"operation_id": f"op_model_{n}", "output": output, "accounting": accounting} for n in range(1, 5)]
    return {"candidates": [{"cases": [{"case_id": 7, "operations": operations}]}]}


def test_extracts_one_row_per_call() -> None:
    answers = {"7": {f"seed_{n}_answer": "C" for n in range(4)}}

    rows = extract(report_with("so ANSWER: c"), answers)

    assert [(row["sample"], row["answer"], row["cost_usd"]) for row in rows] == [
        (str(n), "C", "0.001") for n in range(4)
    ]


def test_extract_rejects_answers_that_differ_from_the_table() -> None:
    answers = {"7": {f"seed_{n}_answer": "C" for n in range(4)}}

    with pytest.raises(ValueError, match="differs from the answer table"):
        extract(report_with("ANSWER: D"), answers)
