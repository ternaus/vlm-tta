from __future__ import annotations

import gzip
from typing import TYPE_CHECKING

import pytest
from scripts.analyze_answer_bank import (
    Question,
    ceilings,
    comparisons,
    crop_tags,
    escalation,
    focus,
    groups,
    policies,
    read_calls,
    same_view_escalation,
    same_view_vote,
    view_vote,
)
from scripts.analyze_vote_budget import Call, Outcome

if TYPE_CHECKING:
    from pathlib import Path

VIEWS = ("original", "reduced", "center", "tiles")


def calls(answers: str, cost: float = 0.001) -> tuple[Call, ...]:
    return tuple(Call(answer, cost) for answer in answers)


def question(**views: str) -> Question:
    costs = {"original": 0.001, "reduced": 0.001, "center": 0.002, "tiles": 0.003}
    return Question("dev_Art_1", "A", {view: calls(views.get(view, "AAAA"), costs[view]) for view in VIEWS})


def test_one_call_of_a_view_scores_its_share_of_correct_samples() -> None:
    outcome = same_view_vote(question(tiles="ABBB"), "tiles", 1)

    assert (outcome.accuracy, outcome.cost) == (0.25, pytest.approx(0.003))


def test_view_vote_averages_over_one_sample_per_view() -> None:
    # Original is right on half of its samples and wins ties; tiles is always wrong.
    outcome = view_vote(question(original="AABB", tiles="BBBB"), ("original", "tiles"))

    assert outcome.accuracy == 0.5
    assert outcome.cost == pytest.approx(0.004)


def test_escalation_stops_when_two_answers_agree() -> None:
    # Original and reduced always agree on A, so center and tiles are never called.
    outcome = escalation(question(), ("original", "reduced", "center", "tiles"))

    assert (outcome.accuracy, outcome.calls) == (1, 2)


def test_escalation_reaches_later_views_on_disagreement() -> None:
    outcome = escalation(question(reduced="BBBB", center="BBBB"), ("original", "reduced", "center", "tiles"))

    # A, B, then B agrees with B: three calls and a wrong answer every time.
    assert (outcome.accuracy, outcome.calls) == (0, 3)
    assert outcome.cost == pytest.approx(0.004)


def test_same_view_escalation_matches_stopping_at_first_agreement() -> None:
    outcome = same_view_escalation(question(original="AAAB"), "original")

    assert outcome.calls == pytest.approx(2.5)


def test_policies_cover_votes_view_sets_and_escalation_orders() -> None:
    named = policies(VIEWS, samples=4)

    assert next(iter(named)) == "original x1"
    assert len(named) == 4 * 4 + 11 + 4 + 6
    assert "original then tiles>center>reduced until agreement" in named


def test_ceilings_count_questions_any_sample_answers() -> None:
    result = ceilings([question(original="BBBB", tiles="BBBA"), question(original="BBBB", reduced="BBBB")])

    assert result["original"] == 0
    assert result["tiles"] == 1
    assert result["any view"] == 1


def test_groups_report_focus_accuracy_per_tag_value() -> None:
    first = Question("dev_Art_1", "A", {}, {"images": "one"})
    second = Question("dev_Art_2", "A", {}, {"images": "several"})
    focused = focus(VIEWS, 4)
    per_question = {name: [Outcome(1.0, 1, 0.0), Outcome(0.0, 1, 0.0)] for name in focused}

    result = groups([first, second], per_question, focused)

    assert result["images: one"] == {"questions": 1} | dict.fromkeys(focused, 1.0)
    assert result["images: several"]["original x1"] == 0


def test_comparisons_pair_each_view_with_the_original_at_matched_cost() -> None:
    pairs = comparisons(("original", "trimmed", "localized"), samples=4)

    assert pairs == [
        ("trimmed x1", "original x1"),
        ("localized x1", "original x1"),
        ("original until agreement", "original x1"),
        ("vote original+trimmed+localized", "original x3"),
        ("original then trimmed>localized until agreement", "original until agreement"),
    ]
    assert all(name in policies(("original", "trimmed", "localized"), 4) for pair in pairs for name in pair)


def test_comparisons_skip_the_matched_vote_when_views_outnumber_samples() -> None:
    pairs = comparisons(("original", "a", "b"), samples=2)

    assert not any(name.startswith("vote") for name, _ in pairs)
    assert focus(("original", "a", "b"), 2)[-1] == "b x1"


def test_groups_leave_out_traits_every_question_shares() -> None:
    questions = [Question("dev_Art_1", "A", {}, {"part": "dev"}), Question("dev_Art_2", "A", {}, {"part": "dev"})]

    assert groups(questions, {"original x1": [Outcome(1.0, 1, 0.0)] * 2}, ["original x1"]) == {}


def test_read_calls_merges_tables_and_marks_views_that_added_crops(tmp_path: Path) -> None:
    header = "mmmu_id,view,sample,answer,cost_usd,crops\n"
    (tmp_path / "a.csv").write_text(header + "dev_Art_1,trimmed,0,A,0.001,1\ndev_Art_2,trimmed,0,B,0.001,0\n")
    (tmp_path / "b.csv").write_text("mmmu_id,view,sample,answer,cost_usd\ndev_Art_1,original,0,C,0.002\n")

    calls, cropped = read_calls([tmp_path / "a.csv", tmp_path / "b.csv"])

    assert [call.answer for call in calls["dev_Art_1"]["original"]] == ["C"]
    assert cropped == {("dev_Art_1", "trimmed")}
    assert crop_tags("dev_Art_2", ["trimmed"], cropped) == {"trimmed crops": "none"}


def test_a_bank_of_one_view_has_no_view_vote_or_view_escalation() -> None:
    assert list(policies(("original",), 2)) == ["original x1", "original x2", "original until agreement"]
    assert comparisons(("original",), 2) == [("original until agreement", "original x1")]
    assert focus(("original",), 2) == ["original x1", "original until agreement"]


def test_read_calls_reads_the_compressed_copy_of_a_table(tmp_path: Path) -> None:
    with gzip.open(tmp_path / "calls.csv.gz", "wt", newline="") as stream:
        stream.write("mmmu_id,view,answer,cost_usd\nq1,original,A,0.5\n")

    calls, _ = read_calls([tmp_path / "calls.csv"])

    assert calls["q1"]["original"] == [Call("A", 0.5)]
