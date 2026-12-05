from __future__ import annotations

import json
from collections import Counter
from typing import Any

import pytest
from scripts.make_validation_split import Case, allocate, baseline_outcome, build_cases, hosted_image_counts


def cases_for(strata: dict[tuple[str, str], int]) -> list[Case]:
    cases: list[Case] = []
    for (subject, outcome), size in strata.items():
        start = len(cases) + 1
        cases.extend(Case(start + index, f"{subject}_{index}", subject, 1, outcome) for index in range(size))
    return cases


@pytest.mark.parametrize(
    ("score", "answers", "expected"),
    [
        ("1", ["A", "A", "A", "A"], "unanimous_correct"),
        ("0", ["B", "B", "B", "B"], "unanimous_wrong"),
        ("1", ["A", "A", "A", "C"], "split_vote"),
        ("0", ["A", "B", "A", "B"], "split_vote"),
    ],
)
def test_classifies_baseline_vote(score: str, answers: list[str], expected: str) -> None:
    assert baseline_outcome(score, answers) == expected


def test_allocates_exact_total_with_each_stratum_within_one_case_of_its_share() -> None:
    strata = {("Art", "unanimous_correct"): 25, ("Art", "unanimous_wrong"): 4, ("Math", "split_vote"): 7}
    cases = cases_for(strata)

    assignment = allocate(cases, "seed", dev_cases=12)

    assert Counter(assignment.values())["development"] == 12
    chosen = Counter((case.subject, case.outcome) for case in cases if assignment[case.case_id] == "development")
    for key, size in strata.items():
        assert abs(chosen[key] - size * 12 / len(cases)) < 1


def test_assignment_is_reproducible_and_depends_on_seed() -> None:
    cases = cases_for({("Art", "unanimous_correct"): 60})

    first = allocate(cases, "seed-a", dev_cases=20)

    assert allocate(list(reversed(cases)), "seed-a", dev_cases=20) == first
    assert allocate(cases, "seed-b", dev_cases=20) != first


def hosted_report(image_counts: list[int]) -> dict[str, object]:
    cases = [
        {
            "case_id": str(case_id),
            "input": json.dumps({"messages": [{"content": [{"type": "image_url"}] * count + [{"type": "text"}]}]}),
        }
        for case_id, count in enumerate(image_counts, start=1)
    ]
    return {"candidates": [{"cases": cases}]}


def test_builds_cases_in_benchmark_order() -> None:
    rows: list[dict[str, Any]] = [
        {"id": "validation_Art_1", "subject": "Art", "image_1": {}, "image_2": None},
        {"id": "validation_Math_2", "subject": "Math", "image_1": {}, "image_2": {}},
    ]
    votes = [
        {"case_id": "2", "score": "0", **{f"seed_{seed}_answer": "B" for seed in range(4)}},
        {"case_id": "1", "score": "1", **{f"seed_{seed}_answer": "A" for seed in range(4)}},
    ]

    cases = build_cases(rows, hosted_image_counts(hosted_report([1, 2])), votes)

    assert cases == [
        Case(1, "validation_Art_1", "Art", 1, "unanimous_correct"),
        Case(2, "validation_Math_2", "Math", 2, "unanimous_wrong"),
    ]


def test_rejects_dataset_rows_that_do_not_match_hosted_images() -> None:
    rows = [{"id": "validation_Art_1", "subject": "Art", "image_1": {}}]
    votes = [{"case_id": "1", "score": "1", **{f"seed_{seed}_answer": "A" for seed in range(4)}}]

    with pytest.raises(ValueError, match="validation_Art_1"):
        build_cases(rows, hosted_image_counts(hosted_report([2])), votes)
