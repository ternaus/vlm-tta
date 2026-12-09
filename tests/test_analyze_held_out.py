from __future__ import annotations

import pytest
from scripts.analyze_answer_bank import Question
from scripts.analyze_held_out import analyze, holm, listed, padded, permutation_p
from scripts.analyze_vote_budget import Call


def question(mmmu_id: str, original: str, tiles: str) -> Question:
    found = {"G:original": original, "G:tiles": tiles}
    calls = {key: padded([Call(a, 0.001) for a in answers], 2) for key, answers in found.items()}
    return Question(mmmu_id, "A", calls, {"unanswered": str(4 - len(original) - len(tiles))})


def test_holm_scales_by_rank_and_stays_monotonic() -> None:
    assert holm([0.04, 0.01, 0.03]) == pytest.approx([0.06, 0.03, 0.06])
    assert holm([0.9, 0.8]) == [1.0, 1.0]


def test_permutation_p_is_one_without_differences_and_small_when_all_agree() -> None:
    assert permutation_p([0.0] * 20, 1000, 1) == 1
    assert permutation_p([1.0] * 20, 1000, 1) < 0.01


def test_padding_adds_answerless_calls_and_rejects_extra_ones() -> None:
    assert padded([Call("A", 0.5)], 3) == (Call("A", 0.5), Call("", 0.0), Call("", 0.0))
    with pytest.raises(ValueError, match="more than"):
        padded([Call("A", 0.5)] * 3, 2)


def test_analysis_reports_primary_comparisons_with_and_without_incomplete_questions() -> None:
    cfg = {
        "policies": {"once": {"calls": ["G:original"]}, "tiles": {"calls": ["G:tiles"]}},
        "primary": {"tiles over original": ["tiles", "once"]},
        "analysis": {"bootstrap_samples": 100, "bootstrap_seed": 1, "permutation_samples": 100, "permutation_seed": 1},
    }
    questions = [question("a", "BB", "AA"), question("b", "AA", "")]

    summary = analyze(questions, {"G:tiles": 2}, cfg)

    assert summary["primary"]["tiles over original"]["difference"] == 0
    assert summary["complete_cases"]["questions"] == 1
    assert summary["complete_cases"]["primary"]["tiles over original"]["difference"] == 1


def test_a_model_may_take_its_views_from_several_tables() -> None:
    assert listed("a.csv") == ["a.csv"]
    assert listed(["a.csv", "b.csv"]) == ["a.csv", "b.csv"]
