from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from scripts.analyze_answer_bank import Question
from scripts.analyze_pilot import assess, usage
from scripts.analyze_vote_budget import Call

if TYPE_CHECKING:
    from pathlib import Path


def question(gemini: str, haiku: str, candidate: str) -> Question:
    calls = {"gemini": gemini, "haiku": haiku, "candidate": candidate}
    return Question(
        "dev_Art_1", "A", {model: tuple(Call(a, 0.001) for a in answers) for model, answers in calls.items()}
    )


def test_a_candidate_can_overturn_gemini_only_with_a_second_model() -> None:
    questions = [question("BBBB", "AAAA", "A"), question("AAAA", "AAAA", "B"), question("AAAA", "AAAA", "A")]

    result = assess(questions, {"bootstrap_samples": 100, "bootstrap_seed": 1})

    assert result["accuracy"] == result["gemini_accuracy"] == pytest.approx(2 / 3)
    assert result["gemini_or_candidate_ceiling"] == 1
    votes = result["votes_against_three_gemini"]
    assert votes["gemini haiku candidate"]["accuracy"] == 1
    assert votes["gemini gemini candidate"]["accuracy"] == pytest.approx(2 / 3)


def test_usage_averages_cost_and_takes_median_latency(tmp_path: Path) -> None:
    table = tmp_path / "calls.csv"
    table.write_text("cost_usd,wall_seconds,completion_tokens\n0.001,2,10\n0.003,4,30\n0.002,9,20\n")

    assert usage(table) == {"cost_per_call_usd": 0.002, "median_wall_seconds": 4, "median_completion_tokens": 20}
