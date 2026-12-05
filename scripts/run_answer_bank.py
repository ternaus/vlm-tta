"""Record independent answers to every view of every development question.

Each call sends one view of one MMMU question through the ScreamingFace chat route, with the
hosted benchmark's prompt and images, web search off, response caching off and no SDK retries.
A question gets `samples` calls per view, each with its own seed. Every attempt is appended to
`<output>/calls.jsonl`; a rerun skips the calls that already have an answer. Failed calls are
retried up to `attempts` times in all, and every attempt is kept.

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
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import screamingface as sf
from PIL import Image

from scripts.mmmu_source import Source, benchmark_images, prompt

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
    "trace_id",
]

Part = bytes | str


@dataclass(frozen=True)
class Question:
    mmmu_id: str
    gold: str
    text: str
    images: tuple[bytes, ...]


@dataclass(frozen=True)
class Task:
    question: Question
    view: str
    sample: int

    @property
    def key(self) -> tuple[str, str, int]:
        return self.question.mmmu_id, self.view, self.sample


def encode_png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def reduced(raw: bytes, max_edge: int) -> bytes:
    image = Image.open(io.BytesIO(raw))
    if max(image.size) <= max_edge:
        return raw
    image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
    return encode_png(image)


def center_crop(raw: bytes, fraction: float) -> bytes:
    image = Image.open(io.BytesIO(raw))
    width, height = image.size
    crop_width, crop_height = round(width * fraction), round(height * fraction)
    left, top = (width - crop_width) // 2, (height - crop_height) // 2
    return encode_png(image.crop((left, top, left + crop_width, top + crop_height)))


def tiles(raw: bytes, fraction: float) -> list[tuple[str, bytes]]:
    """Two tiles at either end of the long axis, each spanning `fraction` of it."""
    image = Image.open(io.BytesIO(raw))
    width, height = image.size
    if width >= height:
        tile = round(width * fraction)
        boxes = [("left", (0, 0, tile, height)), ("right", (width - tile, 0, width, height))]
    else:
        tile = round(height * fraction)
        boxes = [("top", (0, 0, width, tile)), ("bottom", (0, height - tile, width, height))]
    return [(side, encode_png(image.crop(box))) for side, box in boxes]


def view_parts(images: tuple[bytes, ...], view: str, cfg: dict[str, Any]) -> list[Part]:
    """The view's images in question order, with each added detail labelled by its source image."""
    fraction = cfg["crop_fraction"]
    if view == "original":
        return list(images)
    if view == "reduced":
        return [reduced(image, cfg["reduced_max_edge"]) for image in images]
    details: list[Part] = []
    for number, image in enumerate(images, start=1):
        if view == "center":
            details += [
                f"Detail of <image {number}>: the center, {fraction:.0%} of its width and height.",
                center_crop(image, fraction),
            ]
        elif view == "tiles":
            for side, crop in tiles(image, fraction):
                details += [f"Detail of <image {number}>: the {side} {fraction:.0%} of its long side.", crop]
        else:
            msg = f"Unknown view {view!r}"
            raise ValueError(msg)
    return [*images, *details]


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


def model_url4(cfg: dict[str, Any], seed: int) -> str:
    params = "&".join(f"{name}={str(value).lower()}" for name, value in cfg["params"].items())
    return f"(model_1:0.0:/{cfg['model']}?{params}&seed={seed}&q=($input)!'{cfg['instruction']}')!'$model_1'"


def extract_answer(text: str, pattern: str) -> str:
    letters = re.findall(pattern, text, flags=re.IGNORECASE)
    return letters[-1].upper() if letters else ""


def development_ids(path: Path) -> list[str]:
    with path.open(newline="") as stream:
        return [row["mmmu_id"] for row in csv.DictReader(stream) if row["split"] == "development"]


def is_question(row: dict[str, Any]) -> bool:
    return row["question_type"] == "multiple-choice" and row["image_1"] is not None


def load_questions(cfg: dict[str, Any]) -> list[Question]:
    rows: list[dict[str, Any]] = []
    for part in cfg["questions"]:
        source = Source(part["dataset"], part["revision"])
        if "split_cases" in part:
            rows += source.rows(development_ids(Path(part["split_cases"]))).values()
        else:
            for subject in SUBJECTS:
                rows += filter(is_question, source.subject_rows(subject, part["split"]))
        LOGGER.info("Loaded %d questions through %s.", len(rows), part["split"])
    ids = sorted(row["id"] for row in rows)
    digest = hashlib.sha256("".join(f"{i}\n" for i in ids).encode()).hexdigest()
    if digest != cfg["sorted_ids_sha256"]:
        msg = f"Question IDs hash to {digest}, not {cfg['sorted_ids_sha256']}"
        raise ValueError(msg)
    return [Question(row["id"], row["answer"], prompt(row), tuple(benchmark_images(row))) for row in rows]


def schedule(questions: list[Question], views: list[str], samples: int, seed: str) -> list[Task]:
    """Every (question, view, sample) call in a fixed pseudo-random order, so arms share drift."""
    tasks = [Task(question, view, sample) for question in questions for view in views for sample in range(samples)]
    return sorted(tasks, key=lambda task: hashlib.sha256(f"{seed}:{task.key}".encode()).hexdigest())


def read_records(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines()]


def record_key(record: dict[str, Any]) -> tuple[str, str, int]:
    return record["mmmu_id"], record["view"], record["sample"]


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
        cost = record.get("response", {}).get("screamingface", {}).get("cost_usd")
        self.spent += Decimal(cost or 0)


async def call(client: sf.AsyncClient, task: Task, cfg: dict[str, Any], attempt: int) -> dict[str, Any]:
    execution = cfg["execution"]
    parts = view_parts(task.question.images, task.view, cfg["views"])
    messages = chat_messages(parts, task.question.text)
    record: dict[str, Any] = {
        "mmmu_id": task.question.mmmu_id,
        "view": task.view,
        "sample": task.sample,
        "attempt": attempt,
        "images": [
            {"bytes": len(part), "sha256": hashlib.sha256(part).hexdigest()}
            for part in parts
            if isinstance(part, bytes)
        ],
        "request_body_bytes": len(json.dumps(messages)),
        "started_at": datetime.now(UTC).isoformat(),
    }
    started = time.monotonic()
    try:
        reply = await client.chat.completions.create(
            model=sf.Url4(model_url4(cfg, task.sample)),
            messages=messages,
            use_cache=execution["use_cache"],
            max_retries=0,
            timeout=execution["timeout_s"],
        )
        record["response"] = reply.to_dict()
    except sf.AuthenticationError:
        raise
    except sf.ScreamingFaceError as error:
        record["error"] = {
            "type": type(error).__name__,
            "code": error.code,
            "status": error.status,
            "trace_id": error.trace_id,
            "cause": repr(error.__cause__),
        }
    record["wall_seconds"] = round(time.monotonic() - started, 3)
    return record


async def run_task(
    client: sf.AsyncClient, task: Task, cfg: dict[str, Any], ledger: Ledger, gate: asyncio.Semaphore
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
        sum((Decimal(r["response"]["screamingface"]["cost_usd"] or 0) for r in records if "response" in r), Decimal()),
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
        "cost_usd": response["screamingface"]["cost_usd"],
        "wall_seconds": record["wall_seconds"],
        "trace_id": response["screamingface"]["trace_id"],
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
        "cost_usd": str(sum((Decimal(row["cost_usd"] or 0) for row in rows), Decimal())),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Record answers to every view of the development questions.")
    parser.add_argument("command", choices=["run", "summarize"])
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--only", help="comma-separated MMMU IDs, for a pilot")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    cfg = tomllib.loads(args.config.read_text())
    args.output.mkdir(parents=True, exist_ok=True)
    if args.command == "run":
        if sf.__version__ != cfg["sdk_version"]:
            parser.error(f"Use ScreamingFace SDK {cfg['sdk_version']}.")
        questions = load_questions(cfg)
        if args.only:
            wanted = set(args.only.split(","))
            questions = [question for question in questions if question.mmmu_id in wanted]
        execution = cfg["execution"]
        tasks = schedule(questions, cfg["views"]["names"], execution["samples"], execution["order_seed"])
        ledger = asyncio.run(run(cfg, tasks, args.output))
        LOGGER.info("Finished; $%s spent in all.", ledger.spent)
    LOGGER.info("%s", json.dumps(summarize(cfg, args.output), indent=2))


if __name__ == "__main__":
    main()
