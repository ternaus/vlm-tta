"""Rewrite the question text of every development question in several styles.

Each (question, style) is one text-only call through the answer bank's runner: the model sees the
question without its options and the style's instruction, and no image. The options are never
sent, so they stay verbatim when the rewritten question is placed in the benchmark prompt.
`run` makes the calls; `summarize` writes one row per (question, style) to `rewrites.csv`, with the
checks that the rewrite failed. A rewrite that fails a check is kept and flagged, not retried.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import logging
import re
import tomllib
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Any

import screamingface as sf

from scripts.mmmu_source import prompt
from scripts.run_answer_bank import (
    Task,
    check_ids,
    read_records,
    read_rows,
    record_cost,
    record_key,
    run,
    schedule,
)
from scripts.views import Question

LOGGER = logging.getLogger(__name__)
NUMBER = re.compile(r"\d+(?:\.\d+)?")
IMAGE_REFERENCE = re.compile(r"<image \d+>")
TABLE_FIELDS = ["mmmu_id", "style", "attempt", "question", "prompt", "failed_checks", "cost_usd"]


def failed_checks(original: str, rewritten: str) -> list[str]:
    """Which checks the rewrite fails: it is empty, states an answer, or drops a number or image reference."""
    failed = []
    if not rewritten.strip():
        failed.append("empty")
    if re.search(r"\bANSWER\s*:", rewritten, flags=re.IGNORECASE):
        failed.append("states_answer")
    if any(number not in rewritten for number in NUMBER.findall(original)):
        failed.append("drops_number")
    if any(reference not in rewritten for reference in IMAGE_REFERENCE.findall(original)):
        failed.append("drops_image_reference")
    return failed


def rewrite_tasks(rows: list[dict[str, Any]], styles: list[str], seed: str) -> list[Task]:
    """One call per (question, style), in the runner's fixed order; the call sends the question alone."""
    questions = [Question(row["id"], row["answer"], row["question"], (), (), row["question"]) for row in rows]
    return schedule(questions, styles, 1, seed)


def reply_text(record: dict[str, Any]) -> str:
    return (record["response"]["choices"][0]["message"]["content"] or "").strip()


def table_rows(rows: list[dict[str, Any]], records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The last answered attempt of every (question, style), in question and style order."""
    by_id = {row["id"]: row for row in rows}
    answered = {record_key(record): record for record in records if "response" in record}
    table = []
    for (mmmu_id, style, _), record in sorted(answered.items()):
        text = reply_text(record)
        table.append(
            {
                "mmmu_id": mmmu_id,
                "style": style,
                "attempt": record["attempt"],
                "question": text,
                "prompt": prompt(by_id[mmmu_id], text),
                "failed_checks": "+".join(failed_checks(by_id[mmmu_id]["question"], text)),
                "cost_usd": record_cost(record),
            }
        )
    return table


def summarize(cfg: dict[str, Any], rows: list[dict[str, Any]], output: Path) -> dict[str, Any]:
    records = read_records(output / "calls.jsonl")
    table = table_rows(rows, records)
    with (output / "rewrites.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=TABLE_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)
    flagged = Counter(check for row in table for check in row["failed_checks"].split("+") if check)
    return {
        "attempts": len(records),
        "rewrites": len(table),
        "planned": len(rows) * len(cfg["rewrites"]["styles"]),
        "failed_attempts": dict(Counter(r["error"]["code"] for r in records if "error" in r)),
        "failed_checks": dict(flagged),
        "cost_usd": str(sum((row["cost_usd"] for row in table), Decimal())),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Rewrite the development questions in several styles.")
    parser.add_argument("command", choices=["run", "summarize"])
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--only", help="comma-separated MMMU IDs, for a pilot")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    cfg = tomllib.loads(args.config.read_text())
    rows = read_rows(cfg)
    check_ids([row["id"] for row in rows], cfg["sorted_ids_sha256"])
    args.output.mkdir(parents=True, exist_ok=True)
    if args.command == "run":
        if sf.__version__ != cfg["sdk_version"]:
            parser.error(f"Use ScreamingFace SDK {cfg['sdk_version']}.")
        wanted = set(args.only.split(",")) if args.only else {row["id"] for row in rows}
        tasks = rewrite_tasks(
            [row for row in rows if row["id"] in wanted], cfg["rewrites"]["styles"], cfg["execution"]["order_seed"]
        )
        ledger = asyncio.run(run(cfg, tasks, args.output))
        LOGGER.info("Finished; $%s spent in all.", ledger.spent)
    LOGGER.info("%s", json.dumps(summarize(cfg, rows, args.output), indent=2))


if __name__ == "__main__":
    main()
