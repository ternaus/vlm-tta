from __future__ import annotations

import asyncio
import json
from collections import Counter
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import pytest
from scripts.rewrite_questions import failed_checks, rewrite_tasks, summarize, table_rows
from scripts.run_answer_bank import Ledger, run_task

from tests.test_run_answer_bank import FakeClient

if TYPE_CHECKING:
    from pathlib import Path

ROWS = [
    {
        "id": "dev_Art_1",
        "answer": "A",
        "question": "<image 1> A rod of 2.5 m weighs 10 kg. Which is heavier?",
        "options": "['rod', 'bar']",
    },
    {"id": "dev_Art_2", "answer": "B", "question": "Which is older?", "options": "['x', 'y', 'z']"},
]
CFG: dict[str, Any] = {
    "model": "openrouter/google/gemini-3-flash-preview",
    "instruction": "unused",
    "instructions": {"child": "Make it simple.", "expert": "Make it precise."},
    "params": {"web_search": False, "temperature": 0.0, "max_tokens": 2048},
    "views": {"format": "PNG"},
    "rewrites": {"styles": ["child", "expert"]},
    "execution": {"use_cache": False, "timeout_s": 10, "attempts": 3, "retry_backoff_s": 0, "max_failures_in_row": 2},
}


def test_a_faithful_rewrite_passes_every_check() -> None:
    original = "<image 1> A rod of 2.5 m weighs 10 kg."

    assert failed_checks(original, "Look at <image 1>. A 2.5 m rod weighs 10 kg.") == []


@pytest.mark.parametrize(
    ("rewritten", "failed"),
    [
        ("  ", ["empty", "drops_number", "drops_image_reference"]),
        ("<image 1> A 2.5 m rod weighs 10 kg. ANSWER: A", ["states_answer"]),
        ("<image 1> A 2.5 m rod weighs a lot.", ["drops_number"]),
        ("A 2.5 m rod weighs 10 kg.", ["drops_image_reference"]),
    ],
)
def test_each_failed_check_is_named(rewritten: str, failed: list[str]) -> None:
    assert failed_checks("<image 1> A rod of 2.5 m weighs 10 kg.", rewritten) == failed


def test_one_text_only_task_per_question_and_style() -> None:
    tasks = rewrite_tasks(ROWS, ["child", "expert"], "seed")

    assert sorted(task.key for task in tasks) == [
        (i, s, 0) for i in ("dev_Art_1", "dev_Art_2") for s in ("child", "expert")
    ]
    assert {task.question.text for task in tasks} == {row["question"] for row in ROWS}
    assert all(task.question.images == () for task in tasks)


def run_rewrites(tmp_path: Path, replies: list[str | None]) -> None:
    client: Any = FakeClient(replies)
    ledger = Ledger(tmp_path / "calls.jsonl", Decimal(1), Decimal(), Counter())
    for task in rewrite_tasks(ROWS[:1], ["child", "expert"], "seed"):
        asyncio.run(run_task(client, task, CFG, ledger, asyncio.Semaphore(1)))
    assert client.completions.models


def test_table_keeps_the_options_out_of_the_rewrite_and_flags_a_bad_one(tmp_path: Path) -> None:
    run_rewrites(tmp_path, ["[A rod of 2.5 m weighs 10 kg, see <image 1>.", "[A rod weighs a lot, see <image 1>."])

    summary = summarize(CFG, ROWS, tmp_path)

    rows = {
        row["style"]: row
        for row in table_rows(ROWS, [json.loads(line) for line in (tmp_path / "calls.jsonl").read_text().splitlines()])
    }
    assert set(rows) == {"child", "expert"}
    assert all(row["prompt"].endswith("\n\nA) rod\nB) bar") for row in rows.values())
    assert sorted(row["failed_checks"] for row in rows.values()) == ["", "drops_number"]
    assert summary["rewrites"] == 2
    assert summary["planned"] == 4
    assert summary["failed_checks"] == {"drops_number": 1}
    assert (tmp_path / "rewrites.csv").read_text().splitlines()[0].startswith("mmmu_id,style,attempt,question,prompt")
