from __future__ import annotations

import pytest
from scripts.analyze_answer_bank import Question
from scripts.analyze_cross_model import agreement, analyze, ceilings, sequence_outcome
from scripts.analyze_vote_budget import Call


def question(gemini: str, haiku: str, gold: str = "A") -> Question:
    calls = {"G": tuple(Call(a, 0.001) for a in gemini), "H": tuple(Call(a, 0.002) for a in haiku)}
    return Question("dev_Art_1", gold, calls)


def test_a_tie_goes_to_the_earliest_call() -> None:
    split = question("AAAA", "BBBB")

    assert sequence_outcome(split, "GH", stop_at_agreement=False).accuracy == 1
    assert sequence_outcome(split, "HG", stop_at_agreement=False).accuracy == 0


def test_two_models_outvote_the_first_and_costs_add_per_call() -> None:
    outcome = sequence_outcome(question("BBBB", "AAAA"), "GHH", stop_at_agreement=False)

    assert (outcome.accuracy, outcome.calls) == (1, 3)
    assert outcome.cost == pytest.approx(0.005)


def test_repeated_model_samples_are_drawn_without_replacement() -> None:
    # Only two of the twelve ordered pairs of AABB agree on A; ties go to the first call.
    outcome = sequence_outcome(question("AABB", "AAAA"), "GG", stop_at_agreement=False)

    assert outcome.accuracy == 0.5


def test_escalation_stops_when_the_models_agree() -> None:
    outcome = sequence_outcome(question("AAAA", "AAAA"), "GHGG", stop_at_agreement=True)

    assert (outcome.calls, outcome.accuracy) == (2, 1)


def test_agreement_splits_accuracy_by_whether_the_models_agree() -> None:
    result = agreement([question("AAAA", "AAAA"), question("AAAA", "BBBB")], "G", "H")

    assert result == {
        "share_agreeing": 0.5,
        "accuracy_when_agreeing": 1,
        "G_accuracy_when_differing": 1,
        "H_accuracy_when_differing": 0,
    }


def test_ceilings_count_questions_either_model_answers() -> None:
    result = ceilings([question("BBBB", "BBBA"), question("BBBB", "BBBB")], ["G", "H"])

    assert result == {"G": 0, "H": 0.5, "any model": 0.5}


def test_analyze_compares_each_policy_with_the_first_model_alone() -> None:
    cfg = {
        "models": {"G": {}, "H": {}},
        "policies": {"vote": ["GHH"]},
        "analysis": {"bootstrap_samples": 100, "bootstrap_seed": 1},
    }

    summary = analyze([question("BBBB", "AAAA"), question("AAAA", "AAAA")], cfg)

    row = summary["policies"]["vote GHH"]
    assert (row["accuracy"], row["gain_over_GGG"]) == (1, 0.5)


def test_analyze_adds_each_configured_baseline_and_every_pair_of_models() -> None:
    calls = {
        name: tuple(Call(a, 0.001) for a in answers)
        for name, answers in zip("QGH", ["BBBB", "AAAA", "CCCC"], strict=True)
    }
    other = {name: tuple(Call("A", 0.001) for _ in range(4)) for name in "QGH"}
    cfg = {
        "models": {"Q": {}, "G": {}, "H": {}},
        "policies": {"vote": ["QGH"]},
        "analysis": {"bootstrap_samples": 100, "bootstrap_seed": 1, "baselines": ["Q", "G"]},
    }

    summary = analyze([Question("dev_Art_1", "A", calls), Question("dev_Art_2", "A", other)], cfg)

    row = summary["policies"]["vote QGH"]
    assert (row["gain_over_QQQ"], row["gain_over_GGG"]) == (0, -0.5)
    assert set(summary["further_agreement"]) == {"QH", "GH"}
