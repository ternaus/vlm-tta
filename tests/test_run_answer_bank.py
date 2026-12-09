from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import json
from collections import Counter
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import pytest
import screamingface as sf
from PIL import Image
from scripts.run_answer_bank import (
    Ledger,
    Task,
    chat_messages,
    check_ids,
    extract_answer,
    fit_request,
    image_view,
    load_rewrites,
    model_url4,
    run_task,
    sample,
    schedule,
    select,
    summarize,
    view_stage,
    with_candidate,
)
from scripts.views import Question

if TYPE_CHECKING:
    from pathlib import Path

VIEWS = {
    "reduced_max_edge": 512,
    "crop_fraction": 0.6,
    "source_max_edge": 2000,
    "tile_max_edge": 1000,
    "detail_padding": 0.0,
    "detail_max_area": 0.8,
}
CFG: dict[str, Any] = {
    "model": "openrouter/google/gemini-3-flash-preview",
    "instruction": "Answer it.",
    "params": {"web_search": False, "temperature": 0.7, "max_tokens": 4096},
    "views": VIEWS,
    "answer_pattern": r"\bANSWER:\s*([A-J])\b",
    "execution": {
        "use_cache": False,
        "timeout_s": 10,
        "attempts": 3,
        "retry_backoff_s": 0,
        "max_failures_in_row": 2,
    },
}


def png(size: tuple[int, int]) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, (90, 40, 160)).save(buffer, format="PNG")
    return buffer.getvalue()


def test_message_keeps_parts_in_order_before_the_question() -> None:
    image = png((10, 10))

    [message] = chat_messages([image, "label"], "question")

    url = message["content"][0]["image_url"]["url"]
    assert url == "data:image/png;base64," + base64.b64encode(image).decode()
    assert [part.get("text") for part in message["content"][1:]] == ["label", "question"]


def test_model_text_turns_search_off_and_carries_the_seed() -> None:
    assert model_url4(CFG, 3) == (
        "(model_1:0.0:/openrouter/google/gemini-3-flash-preview?web_search=false&temperature=0.7"
        "&max_tokens=4096&seed=3&q=($input)!'Answer it.')!'$model_1'"
    )


@pytest.mark.parametrize(("text", "letter"), [("ANSWER: b then ANSWER: C", "C"), ("no letter", "")])
def test_extracts_last_answer_letter(text: str, letter: str) -> None:
    assert extract_answer(text, CFG["answer_pattern"]) == letter


def question(mmmu_id: str = "dev_Art_1") -> Question:
    return Question(mmmu_id, "A", "Which?", (png((40, 20)),), (png((40, 20)),), "Which?")


def test_schedule_covers_every_call_in_a_fixed_order() -> None:
    questions = [question("dev_Art_1"), question("dev_Art_2")]

    tasks = schedule(questions, ["original", "tiles"], samples=2, seed="s")

    assert len({task.key for task in tasks}) == 8
    assert tasks == schedule(questions, ["original", "tiles"], samples=2, seed="s")
    assert tasks != schedule(questions, ["original", "tiles"], samples=2, seed="other")


class FakeCompletions:
    def __init__(self, outcomes: list[str | None]) -> None:
        self.outcomes = outcomes
        self.models: list[str] = []

    async def create(self, *, model: sf.Url4, **_: object) -> object:
        self.models.append(str(model))
        answer = self.outcomes.pop(0)
        if answer is None:
            message = "lost"
            raise sf.ExecutionError(message, code="inference_outcome_unknown", trace_id="t")
        return FakeReply(answer)


class FakeReply:
    def __init__(self, answer: str) -> None:
        self.answer = answer

    def to_dict(self) -> dict[str, Any]:
        content = self.answer if self.answer.startswith("[") else f"ANSWER: {self.answer}"
        return {
            "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            "screamingface": {"cost_usd": "0.002", "trace_id": "abc"},
        }


class FakeClient:
    def __init__(self, outcomes: list[str | None]) -> None:
        self.completions = FakeCompletions(outcomes)
        self.chat = self


def run_one(
    tmp_path: Path, outcomes: list[str | None], budget: str = "1", cfg: dict[str, Any] = CFG
) -> tuple[Ledger, list[dict[str, Any]]]:
    ledger = Ledger(tmp_path / "calls.jsonl", Decimal(budget), Decimal(), Counter())
    client: Any = FakeClient(outcomes)
    asyncio.run(run_task(client, Task(question(), "original", 1), cfg, ledger, asyncio.Semaphore(1)))
    lines = (tmp_path / "calls.jsonl").read_text().splitlines() if ledger.recorded else []
    return ledger, [json.loads(line) for line in lines]


def test_retries_a_failed_call_and_keeps_every_attempt(tmp_path: Path) -> None:
    ledger, records = run_one(tmp_path, [None, "B"])

    assert [(record["attempt"], "error" in record) for record in records] == [(1, True), (2, False)]
    assert ledger.spent == Decimal("0.002")


def test_gives_up_after_the_attempt_limit(tmp_path: Path) -> None:
    patient = CFG | {"execution": CFG["execution"] | {"max_failures_in_row": 10}}

    _, records = run_one(tmp_path, [None, None, None, "B"], cfg=patient)

    assert [record["error"]["code"] for record in records] == ["inference_outcome_unknown"] * 3


def test_makes_no_call_once_the_budget_is_spent(tmp_path: Path) -> None:
    ledger, records = run_one(tmp_path, ["B"], budget="0")

    assert (ledger.done, records) == (1, [])


def test_summary_tables_answered_calls_only(tmp_path: Path) -> None:
    run_one(tmp_path, [None, "D"])

    summary = summarize(CFG, tmp_path)

    rows = (tmp_path / "calls.csv").read_text().splitlines()
    assert rows[1].startswith("dev_Art_1,original,1,2,D,stop,10,5,0.002,")
    assert summary["failed_attempts"] == {"inference_outcome_unknown": 1}
    assert (summary["answered_calls"], summary["cost_usd"]) == (1, "0.002")


def test_stops_the_run_after_too_many_failures_in_a_row(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="2 calls failed in a row"):
        run_one(tmp_path, [None, None, "B"])


def test_a_rerun_numbers_attempts_after_the_recorded_ones(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "calls.jsonl", Decimal(1), Decimal(), Counter({("dev_Art_1", "original", 1): 3}))
    client: Any = FakeClient(["B"])

    asyncio.run(run_task(client, Task(question(), "original", 1), CFG, ledger, asyncio.Semaphore(1)))

    assert json.loads((tmp_path / "calls.jsonl").read_text())["attempt"] == 4


def test_lets_an_expired_sign_in_stop_the_run(tmp_path: Path) -> None:
    class Expired(FakeCompletions):
        async def create(self, **_: object) -> object:
            message = "expired"
            raise sf.AuthenticationError(message)

    client: Any = FakeClient([])
    client.completions = Expired([])
    ledger = Ledger(tmp_path / "calls.jsonl", Decimal(1), Decimal(), Counter())

    with pytest.raises(sf.AuthenticationError):
        asyncio.run(run_task(client, Task(question(), "original", 1), CFG, ledger, asyncio.Semaphore(1)))


LOCALIZATION = {"instruction": "Locate.", "request": "Reply with JSON.", "params": {"web_search": False}}
BOX_REPLY = '[{"image": 1, "box_2d": [0, 0, 500, 500]}]'


def test_model_text_omits_the_seed_for_a_model_that_rejects_it() -> None:
    unseeded = CFG | {"execution": CFG["execution"] | {"seeded": False}}

    assert "seed" not in model_url4(unseeded, 3)


def test_localized_view_locates_first_then_answers_and_adds_both_costs(tmp_path: Path) -> None:
    cfg = CFG | {"localization": LOCALIZATION}
    client: Any = FakeClient([BOX_REPLY, "C"])
    ledger = Ledger(tmp_path / "calls.jsonl", Decimal(1), Decimal(), Counter())

    asyncio.run(run_task(client, Task(question(), "localized", 0), cfg, ledger, asyncio.Semaphore(1)))

    first, second = client.completions.models
    assert "Locate." in first
    assert "Answer it." in second
    assert ledger.spent == Decimal("0.004")
    summary = summarize(cfg, tmp_path)
    row = (tmp_path / "calls.csv").read_text().splitlines()[1].split(",")
    assert (row[4], row[8], row[-3], row[-2], row[-1]) == ("C", "0.004", "1", "1.0", "0.002")
    assert summary["answered_calls"] == 1


def test_a_failed_answer_after_localization_still_counts_the_localization_spend(tmp_path: Path) -> None:
    cfg = CFG | {"localization": LOCALIZATION}
    client: Any = FakeClient([BOX_REPLY, None, BOX_REPLY, "C"])
    ledger = Ledger(tmp_path / "calls.jsonl", Decimal(1), Decimal(), Counter())

    asyncio.run(run_task(client, Task(question(), "localized", 0), cfg, ledger, asyncio.Semaphore(1)))

    assert ledger.spent == Decimal("0.006")


def test_filter_keeps_questions_whose_source_the_benchmark_shrank() -> None:
    small = question("dev_Art_1")
    large = Question("dev_Art_2", "A", "Which?", (png((1024, 512)),), (png((3000, 1500)),), "Which?")

    assert select([small, large], "source_larger_than_benchmark") == [large]
    assert select([small, large], "all") == [small, large]
    with pytest.raises(ValueError, match="Unknown question filter"):
        select([small], "random")


def test_fit_request_shrinks_edges_until_the_request_fits() -> None:
    noisy = io.BytesIO()
    Image.effect_noise((1600, 1200), 80).convert("RGB").save(noisy, format="PNG")
    large = Question("dev_Art_1", "A", "Which?", (png((40, 20)),), (noisy.getvalue(),), "Which?")
    limit = 1_200_000
    views = VIEWS | {"max_request_bytes": limit}

    unlimited, one = fit_request(large, "source_whole", CFG | {"views": VIEWS}, None)
    parts, scale = fit_request(large, "source_whole", CFG | {"views": views}, None)

    assert one == 1.0
    assert len(json.dumps(chat_messages(unlimited, "Which?"))) > limit
    assert scale < 1.0
    assert len(json.dumps(chat_messages(parts, "Which?"))) <= limit


def test_sample_is_a_fixed_subset_that_depends_on_the_seed() -> None:
    questions = [question(f"dev_Art_{n}") for n in range(12)]

    picked = sample(questions, 4, "s")

    assert len(picked) == 4
    assert picked == sample(list(reversed(questions)), 4, "s")
    assert picked != sample(questions, 4, "other")


def test_candidate_replaces_the_model_and_only_the_params_it_names() -> None:
    cfg = CFG | {"candidates": {"a": {"model": "m/a"}, "b": {"model": "m/b", "params": {"web_search": False}}}}

    assert (with_candidate(cfg, "a")["model"], with_candidate(cfg, "a")["params"]) == ("m/a", CFG["params"])
    assert with_candidate(cfg, "b")["params"] == {"web_search": False}


REWRITE_CFG = CFG | {"rewrites": {"styles": ["child"]}, "instructions": {"child": "Make it simple."}}


def test_a_rewrite_style_sends_the_original_images_and_its_own_instruction() -> None:
    assert (image_view(REWRITE_CFG, "child"), image_view(REWRITE_CFG, "tiles")) == ("original", "tiles")
    assert "Make it simple." in model_url4(REWRITE_CFG, 1, view_stage(REWRITE_CFG, "child"))
    assert view_stage(REWRITE_CFG, "original") is None


def test_schedule_sends_the_rewritten_prompt_only_for_its_style() -> None:
    rewrites = {("dev_Art_1", "child"): "Which one, simply?"}

    tasks = schedule([question()], ["original", "child"], samples=1, seed="s", rewrites=rewrites)

    assert {task.view: task.question.text for task in tasks} == {"original": "Which?", "child": "Which one, simply?"}


def test_load_rewrites_refuses_a_table_that_changed(tmp_path: Path) -> None:
    table = tmp_path / "rewrites.csv"
    table.write_text("mmmu_id,style,prompt\ndev_Art_1,child,Which one?\n")
    digest = hashlib.sha256(table.read_bytes()).hexdigest()
    cfg = {"rewrites": {"table": str(table), "sha256": digest}}

    assert load_rewrites(cfg) == {("dev_Art_1", "child"): "Which one?"}
    table.write_text("mmmu_id,style,prompt\ndev_Art_1,child,Another?\n")
    with pytest.raises(ValueError, match="hashes to"):
        load_rewrites(cfg)


def test_check_ids_ignores_order_and_names_the_mismatch() -> None:
    digest = hashlib.sha256(b"dev_Art_1\ndev_Art_2\n").hexdigest()

    check_ids(["dev_Art_2", "dev_Art_1"], digest)
    with pytest.raises(ValueError, match="Question IDs hash to"):
        check_ids(["dev_Art_1"], digest)
