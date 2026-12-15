"""Record independent answers to every view of every configured question.

Each call sends one view of one MMMU or V* Bench question through the ScreamingFace chat route, with the
benchmark's prompt and images, web search off, response caching off and no SDK retries.
A question gets `samples` calls per view, each with its own seed. The `localized` view first asks
the model where the answer lies, in a call of its own, and crops there. Every attempt is appended to
`<output>/calls.jsonl`; a rerun skips the calls that already have an answer. Failed calls are
retried up to `attempts` times in all, and every attempt is kept.

A view named in `[rewrites] styles` sends the original images with the question rewritten in that
style, read from a pinned table; the options stay as the benchmark gives them.

`run` makes the calls; `summarize` writes one row per answered call to a CSV table.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import csv
import hashlib
import io
import json
import logging
import re
import time
import tomllib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from decimal import Decimal
from functools import partial
from pathlib import Path
from typing import Any

import screamingface as sf
from PIL import Image

from scripts.mmmu_source import BENCHMARK_EDGE, Source, benchmark_images, prompt, source_images, stem
from scripts.views import LOCALIZED, Part, Question, jpeg_within, parse_boxes, scaled_edges, view_parts
from scripts.vstar_source import DATASET as VSTAR
from scripts.vstar_source import vstar_rows
from scripts.zoombench_source import DATASET as ZOOMBENCH
from scripts.zoombench_source import zoombench_rows

LOGGER = logging.getLogger(__name__)
SUBJECTS = [
    "Accounting",
    "Agriculture",
    "Architecture_and_Engineering",
    "Art",
    "Art_Theory",
    "Basic_Medical_Science",
    "Biology",
    "Chemistry",
    "Clinical_Medicine",
    "Computer_Science",
    "Design",
    "Diagnostics_and_Laboratory_Medicine",
    "Economics",
    "Electronics",
    "Energy_and_Power",
    "Finance",
    "Geography",
    "History",
    "Literature",
    "Manage",
    "Marketing",
    "Materials",
    "Math",
    "Mechanical_Engineering",
    "Music",
    "Pharmacy",
    "Physics",
    "Psychology",
    "Public_Health",
    "Sociology",
]
PROGRESS_INTERVAL = 100
ORIGINAL = "original"
SHRINK = 0.85
MIN_SCALE = 0.4
TABLE_FIELDS = [
    "mmmu_id",
    "view",
    "sample",
    "attempt",
    "answer",
    "finish_reason",
    "prompt_tokens",
    "completion_tokens",
    "cost_usd",
    "wall_seconds",
    "crops",
    "edge_scale",
    "localization_cost_usd",
]
ANNOTATED_BENCHMARKS = {VSTAR: vstar_rows, ZOOMBENCH: zoombench_rows}


@dataclass(frozen=True)
class Task:
    question: Question
    view: str
    sample: int

    @property
    def key(self) -> tuple[str, str, int]:
        return self.question.mmmu_id, self.view, self.sample


def media_type(image: bytes) -> str:
    return Image.MIME[Image.open(io.BytesIO(image)).format or "PNG"]


def chat_messages(parts: list[Part], text: str) -> list[dict[str, Any]]:
    content: list[dict[str, Any]] = [
        {"type": "text", "text": part}
        if isinstance(part, str)
        else {
            "type": "image_url",
            "image_url": {"url": f"data:{media_type(part)};base64,{base64.b64encode(part).decode()}"},
        }
        for part in parts
    ]
    return [{"role": "user", "content": [*content, {"type": "text", "text": text}]}]


def image_view(cfg: dict[str, Any], view: str) -> str:
    """The view that builds the images: a rewrite style sends the original images."""
    return ORIGINAL if view in cfg.get("rewrites", {}).get("styles", ()) else view


def fit_request(
    question: Question, view: str, cfg: dict[str, Any], boxes: dict[int, list[float]] | None
) -> tuple[list[Part], float]:
    """The view's parts, with source and tile edges shrunk until the request fits `max_request_bytes`."""
    limit = cfg["views"].get("max_request_bytes")
    scale = 1.0
    while True:
        parts = view_parts(question, view, scaled_edges(cfg["views"], scale), boxes)
        if limit is None or scale <= MIN_SCALE or len(json.dumps(chat_messages(parts, question.text))) <= limit:
            return parts, scale
        scale = round(scale * SHRINK, 4)


def model_url4(cfg: dict[str, Any], seed: int, stage: dict[str, Any] | None = None) -> str:
    """The model text of a call; `stage` holds the instruction and params, by default the answer's."""
    stage = stage or cfg
    params = [f"{name}={str(value).lower()}" for name, value in stage["params"].items()]
    if cfg["execution"].get("seeded", True):
        params.append(f"seed={seed}")
    return f"(model_1:0.0:/{cfg['model']}?{'&'.join(params)}&q=($input)!'{stage['instruction']}')!'$model_1'"


def view_stage(cfg: dict[str, Any], view: str) -> dict[str, Any] | None:
    """The stage of a view that has an instruction of its own, as the rewrite styles do."""
    instruction = cfg.get("instructions", {}).get(view)
    return None if instruction is None else cfg | {"instruction": instruction}


def extract_answer(text: str, pattern: str) -> str:
    letters = re.findall(pattern, text, flags=re.IGNORECASE)
    return letters[-1].upper() if letters else ""


def split_ids(path: Path, split: str) -> list[str]:
    with path.open(newline="") as stream:
        return [row["mmmu_id"] for row in csv.DictReader(stream) if row["split"] == split]


def is_question(row: dict[str, Any]) -> bool:
    return row["question_type"] == "multiple-choice" and row["image_1"] is not None


def read_rows(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for part in cfg["questions"]:
        if loader := ANNOTATED_BENCHMARKS.get(part["dataset"]):
            rows += loader(part["revision"])
            continue
        source = Source(part["dataset"], part["revision"])
        if "split_cases" in part:
            ids = split_ids(Path(part["split_cases"]), part.get("cases", "development"))
            rows += source.rows(ids).values()
        else:
            for subject in SUBJECTS:
                rows += filter(is_question, source.subject_rows(subject, part["split"]))
        LOGGER.info("Loaded %d questions through %s.", len(rows), part["split"])
    return rows


def is_downscaled(question: Question) -> bool:
    """Whether the benchmark shrank any of the question's images."""
    return any(max(Image.open(io.BytesIO(raw)).size) > BENCHMARK_EDGE for raw in question.sources)


def select(questions: list[Question], name: str) -> list[Question]:
    if name == "all":
        return questions
    if name == "source_larger_than_benchmark":
        return [question for question in questions if is_downscaled(question)]
    msg = f"Unknown question filter {name!r}"
    raise ValueError(msg)


def sample(questions: list[Question], size: int, seed: str) -> list[Question]:
    """A fixed pseudo-random subset: the `size` questions whose seeded ID hashes sort first."""
    ranked = sorted(questions, key=lambda q: hashlib.sha256(f"{seed}:{q.mmmu_id}".encode()).hexdigest())
    return ranked[:size]


def with_candidate(cfg: dict[str, Any], name: str) -> dict[str, Any]:
    """The configuration with one candidate's model, and its params where it has its own."""
    return cfg | cfg["candidates"][name]


def build_question(row: dict[str, Any], views: dict[str, Any]) -> Question:
    """A row of any benchmark; originals of the annotated ones are capped at `original_max_edge` and sent as JPEG."""
    if "targets" in row:
        original = jpeg_within(row["image"], views["original_max_edge"])
        stem_text = row["text"].split("\nAnswer with", 1)[0]
        return Question(row["id"], row["answer"], row["text"], (original,), (row["image"],), stem_text, row["targets"])
    return Question(
        row["id"], row["answer"], prompt(row), tuple(benchmark_images(row)), tuple(source_images(row)), stem(row)
    )


def load_questions(cfg: dict[str, Any]) -> list[Question]:
    # Pillow releases the GIL, and one core takes a quarter of an hour on gigabytes of sources.
    with ThreadPoolExecutor() as pool:
        questions = list(pool.map(partial(build_question, views=cfg["views"]), read_rows(cfg)))
    questions = select(questions, cfg.get("question_filter", "all"))
    if "sample_size" in cfg:
        questions = sample(questions, cfg["sample_size"], cfg["sample_seed"])
    check_ids([question.mmmu_id for question in questions], cfg["sorted_ids_sha256"])
    return questions


def check_ids(mmmu_ids: list[str], expected: str) -> None:
    digest = hashlib.sha256("".join(f"{i}\n" for i in sorted(mmmu_ids)).encode()).hexdigest()
    if digest != expected:
        msg = f"Question IDs hash to {digest}, not {expected}"
        raise ValueError(msg)


def load_rewrites(cfg: dict[str, Any]) -> dict[tuple[str, str], str]:
    """The prompt of every (question, style) in the pinned rewrite table."""
    path = Path(cfg["rewrites"]["table"])
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != cfg["rewrites"]["sha256"]:
        msg = f"{path} hashes to {digest}, not {cfg['rewrites']['sha256']}"
        raise ValueError(msg)
    with path.open(newline="") as stream:
        return {(row["mmmu_id"], row["style"]): row["prompt"] for row in csv.DictReader(stream)}


def schedule(
    questions: list[Question],
    views: list[str],
    samples: int,
    seed: str,
    rewrites: dict[tuple[str, str], str] | None = None,
) -> list[Task]:
    """Every (question, view, sample) call in a fixed pseudo-random order, so arms share drift.

    A view that has a rewrite for the question sends the rewritten prompt.
    """
    rewrites = rewrites or {}
    tasks = [
        Task(
            replace(question, text=rewrites[question.mmmu_id, view])
            if (question.mmmu_id, view) in rewrites
            else question,
            view,
            sample,
        )
        for question in questions
        for view in views
        for sample in range(samples)
    ]
    return sorted(tasks, key=lambda task: hashlib.sha256(f"{seed}:{task.key}".encode()).hexdigest())


def read_records(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines()]


def record_key(record: dict[str, Any]) -> tuple[str, str, int]:
    return record["mmmu_id"], record["view"], record["sample"]


def reply_cost(reply: dict[str, Any] | None) -> Decimal:
    return Decimal(reply["screamingface"]["cost_usd"] or 0) if reply else Decimal()


def localization_cost(record: dict[str, Any]) -> Decimal:
    return reply_cost(record.get("localization", {}).get("response"))


def record_cost(record: dict[str, Any]) -> Decimal:
    """What the engine reported for an attempt: the answer call and any localization call."""
    return reply_cost(record.get("response")) + localization_cost(record)


@dataclass
class Ledger:
    """Spend, attempts and consecutive failures, shared by the concurrent calls.

    `recorded` counts every attempt in the file and numbers new ones. `tries` counts this run's
    attempts, which the attempt limit applies to, so a rerun after an outage tries again.
    """

    path: Path
    budget: Decimal
    spent: Decimal
    recorded: Counter[tuple[str, str, int]]
    tries: Counter[tuple[str, str, int]] = field(default_factory=Counter)
    failures_in_row: int = 0
    done: int = 0

    def write(self, record: dict[str, Any]) -> None:
        with self.path.open("a") as stream:
            stream.write(json.dumps(record) + "\n")
        self.recorded[record_key(record)] += 1
        self.tries[record_key(record)] += 1
        self.failures_in_row = 0 if "response" in record else self.failures_in_row + 1
        self.spent += record_cost(record)


async def complete(
    client: sf.AsyncClient, cfg: dict[str, Any], url: str, messages: list[dict[str, Any]]
) -> dict[str, Any]:
    execution = cfg["execution"]
    reply = await client.chat.completions.create(
        model=sf.Url4(url),
        messages=messages,
        use_cache=execution["use_cache"],
        max_retries=0,
        timeout=execution["timeout_s"],
    )
    return reply.to_dict()


async def localize(client: sf.AsyncClient, task: Task, cfg: dict[str, Any]) -> dict[str, Any]:
    """Ask the model for the region of each image that the question needs."""
    stage = cfg["localization"]
    messages = chat_messages(list(task.question.images), f"{task.question.stem}\n\n{stage['request']}")
    reply = await complete(client, cfg, model_url4(cfg, task.sample, stage), messages)
    text = reply["choices"][0]["message"]["content"] or ""
    return {"response": reply, "boxes": parse_boxes(text, len(task.question.images))}


def error_record(error: sf.ScreamingFaceError) -> dict[str, Any]:
    return {
        "type": type(error).__name__,
        "code": error.code,
        "status": error.status,
        "trace_id": error.trace_id,
        "cause": repr(error.__cause__),
    }


async def call(client: sf.AsyncClient, task: Task, cfg: dict[str, Any], attempt: int) -> dict[str, Any]:
    record: dict[str, Any] = {
        "mmmu_id": task.question.mmmu_id,
        "view": task.view,
        "sample": task.sample,
        "attempt": attempt,
        "started_at": datetime.now(UTC).isoformat(),
    }
    started = time.monotonic()
    try:
        boxes = None
        if task.view == LOCALIZED:
            record["localization"] = await localize(client, task, cfg)
            boxes = record["localization"]["boxes"]
        # Cropping and encoding take seconds; on the event loop they time out other calls' connections.
        parts, record["edge_scale"] = await asyncio.to_thread(
            fit_request, task.question, image_view(cfg, task.view), cfg, boxes
        )
        messages = chat_messages(parts, task.question.text)
        images = [part for part in parts if isinstance(part, bytes)]
        record["crops"] = max(len(images) - len(task.question.images), 0)
        record["images"] = [{"bytes": len(image), "sha256": hashlib.sha256(image).hexdigest()} for image in images]
        record["request_body_bytes"] = len(json.dumps(messages))
        record["response"] = await complete(
            client, cfg, model_url4(cfg, task.sample, view_stage(cfg, task.view)), messages
        )
    except sf.AuthenticationError:
        raise
    except sf.ScreamingFaceError as error:
        record["error"] = error_record(error)
    record["wall_seconds"] = round(time.monotonic() - started, 3)
    return record


async def run_task(
    client: sf.AsyncClient,
    task: Task,
    cfg: dict[str, Any],
    ledger: Ledger,
    gate: asyncio.Semaphore,
) -> None:
    execution = cfg["execution"]
    async with gate:
        while ledger.tries[task.key] < execution["attempts"] and ledger.spent < ledger.budget:
            if ledger.failures_in_row >= execution["max_failures_in_row"]:
                msg = f"{ledger.failures_in_row} calls failed in a row; rerun to resume."
                raise RuntimeError(msg)
            record = await call(client, task, cfg, ledger.recorded[task.key] + 1)
            ledger.write(record)
            if "response" in record:
                break
            LOGGER.warning("%s failed with %s.", task.key, record["error"]["code"])
            await asyncio.sleep(execution["retry_backoff_s"] * ledger.tries[task.key])
        ledger.done += 1
        if ledger.done % PROGRESS_INTERVAL == 0:
            LOGGER.info("%d calls finished; $%s spent.", ledger.done, ledger.spent)


async def run(cfg: dict[str, Any], tasks: list[Task], output: Path) -> Ledger:
    records = read_records(output / "calls.jsonl")
    answered = {record_key(record) for record in records if "response" in record}
    ledger = Ledger(
        output / "calls.jsonl",
        Decimal(str(cfg["execution"]["budget_usd"])),
        sum((record_cost(record) for record in records), Decimal()),
        Counter(record_key(record) for record in records),
    )
    pending = [task for task in tasks if task.key not in answered]
    LOGGER.info("%d of %d calls to make; $%s already spent.", len(pending), len(tasks), ledger.spent)
    gate = asyncio.Semaphore(cfg["execution"]["concurrency"])
    async with sf.AsyncClient(engine_url=cfg["engine"]) as client:
        await client.login(timeout=900)
        async with asyncio.TaskGroup() as group:
            for task in pending:
                group.create_task(run_task(client, task, cfg, ledger, gate))
    return ledger


def table_row(record: dict[str, Any], pattern: str) -> dict[str, Any]:
    response = record["response"]
    choice = response["choices"][0]
    return {
        "mmmu_id": record["mmmu_id"],
        "view": record["view"],
        "sample": record["sample"],
        "attempt": record["attempt"],
        "answer": extract_answer(choice["message"]["content"] or "", pattern),
        "finish_reason": choice["finish_reason"],
        "prompt_tokens": response["usage"]["prompt_tokens"],
        "completion_tokens": response["usage"]["completion_tokens"],
        "cost_usd": record_cost(record),
        "wall_seconds": record["wall_seconds"],
        "crops": record["crops"],
        "edge_scale": record["edge_scale"],
        "localization_cost_usd": localization_cost(record) if "localization" in record else "",
    }


def summarize(cfg: dict[str, Any], output: Path) -> dict[str, Any]:
    records = read_records(output / "calls.jsonl")
    rows = [table_row(record, cfg["answer_pattern"]) for record in records if "response" in record]
    rows.sort(key=lambda row: (row["mmmu_id"], row["view"], row["sample"]))
    with (output / "calls.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=TABLE_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return {
        "attempts": len(records),
        "answered_calls": len(rows),
        "failed_attempts": dict(Counter(r["error"]["code"] for r in records if "error" in r)),
        "finish_reasons": dict(Counter(row["finish_reason"] for row in rows)),
        "missing_letters": sum(not row["answer"] for row in rows),
        "cost_usd": str(sum((Decimal(row["cost_usd"]) for row in rows), Decimal())),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Record answers to every view of the development questions.")
    parser.add_argument("command", choices=["run", "summarize"])
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--only", help="comma-separated MMMU IDs, for a pilot")
    parser.add_argument("--candidate", help="the [candidates] entry whose model to call")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    cfg = tomllib.loads(args.config.read_text())
    if args.candidate:
        cfg = with_candidate(cfg, args.candidate)
    args.output.mkdir(parents=True, exist_ok=True)
    if args.command == "run":
        if sf.__version__ != cfg["sdk_version"]:
            parser.error(f"Use ScreamingFace SDK {cfg['sdk_version']}.")
        questions = load_questions(cfg)
        rewrites = load_rewrites(cfg) if "rewrites" in cfg else None
        if args.only:
            wanted = set(args.only.split(","))
            questions = [question for question in questions if question.mmmu_id in wanted]
        execution = cfg["execution"]
        tasks = schedule(questions, cfg["views"]["names"], execution["samples"], execution["order_seed"], rewrites)
        ledger = asyncio.run(run(cfg, tasks, args.output))
        LOGGER.info("Finished; $%s spent in all.", ledger.spent)
    LOGGER.info("%s", json.dumps(summarize(cfg, args.output), indent=2))


if __name__ == "__main__":
    main()
