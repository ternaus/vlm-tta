"""Split the hosted MMMU validation cases into policy-development and held-out parts.

Each case is stratified by MMMU subject and by the outcome of the published
four-call same-image vote. Within a stratum, cases are ordered by a seeded
SHA-256 hash; strata receive development quotas by the largest-remainder rule.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import math
import tomllib
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

LOGGER = logging.getLogger(__name__)
ROWS_URL = "https://datasets-server.huggingface.co/rows"
TREE_URL = "https://huggingface.co/api/datasets/{dataset}/revision/{revision}"
SPLIT_SHARD = "/validation-00000-of-00001.parquet"
PAGE_LENGTH = 100
MAX_IMAGES = 7
VOTES = 4


@dataclass(frozen=True)
class Case:
    case_id: int
    mmmu_id: str
    subject: str
    n_images: int
    outcome: str


def baseline_outcome(score: str, answers: list[str]) -> str:
    if len(set(answers)) > 1:
        return "split_vote"
    return "unanimous_correct" if score == "1" else "unanimous_wrong"


def stable_key(seed: str, value: str) -> str:
    return hashlib.sha256(f"{seed}:{value}".encode()).hexdigest()


def allocate(cases: list[Case], seed: str, dev_cases: int) -> dict[int, str]:
    strata: dict[tuple[str, str], list[Case]] = defaultdict(list)
    for case in cases:
        strata[case.subject, case.outcome].append(case)

    fraction = dev_cases / len(cases)
    quotas = {key: math.floor(len(members) * fraction) for key, members in strata.items()}
    by_remainder = sorted(
        strata,
        key=lambda key: (-(len(strata[key]) * fraction - quotas[key]), stable_key(seed, "/".join(key))),
    )
    for key in by_remainder[: dev_cases - sum(quotas.values())]:
        quotas[key] += 1

    assignment = {}
    for key, members in strata.items():
        ordered = sorted(members, key=lambda case: stable_key(seed, str(case.case_id)))
        for rank, case in enumerate(ordered):
            assignment[case.case_id] = "development" if rank < quotas[key] else "held_out"
    return assignment


def fetch_multiple_choice_rows(dataset: str, revision: str) -> list[dict[str, Any]]:
    with httpx.Client(timeout=60) as client:
        tree = client.get(TREE_URL.format(dataset=dataset, revision=revision)).raise_for_status().json()
        subjects = sorted(
            sibling["rfilename"].removesuffix(SPLIT_SHARD)
            for sibling in tree["siblings"]
            if sibling["rfilename"].endswith(SPLIT_SHARD)
        )
        rows: list[dict[str, Any]] = []
        for subject in subjects:
            params = {"dataset": dataset, "config": subject, "split": "validation", "offset": 0, "length": PAGE_LENGTH}
            page = client.get(ROWS_URL, params=params).raise_for_status().json()
            rows.extend(
                {"subject": subject} | item["row"]
                for item in page["rows"]
                if item["row"]["question_type"] == "multiple-choice"
            )
    return rows


def hosted_image_counts(report: dict[str, Any]) -> dict[int, int]:
    counts = {}
    for case in report["candidates"][0]["cases"]:
        content = json.loads(case["input"])["messages"][0]["content"]
        counts[int(case["case_id"])] = sum(part["type"] == "image_url" for part in content)
    return counts


def build_cases(rows: list[dict[str, Any]], image_counts: dict[int, int], votes: list[dict[str, str]]) -> list[Case]:
    if not len(rows) == len(image_counts) == len(votes):
        msg = f"Case counts differ: {len(rows)} dataset rows, {len(image_counts)} hosted, {len(votes)} votes"
        raise ValueError(msg)
    vote_by_id = {int(vote["case_id"]): vote for vote in votes}
    cases = []
    for case_id, row in enumerate(rows, start=1):
        n_images = sum(row.get(f"image_{index}") is not None for index in range(1, MAX_IMAGES + 1))
        if n_images != image_counts[case_id]:
            msg = f"Case {case_id} ({row['id']}): {n_images} dataset images, {image_counts[case_id]} hosted"
            raise ValueError(msg)
        vote = vote_by_id[case_id]
        answers = [vote[f"seed_{seed}_answer"] for seed in range(VOTES)]
        cases.append(Case(case_id, row["id"], row["subject"], n_images, baseline_outcome(vote["score"], answers)))
    return cases


def write_split(path: Path, cases: list[Case], assignment: dict[int, str]) -> None:
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["case_id", "mmmu_id", "subject", "n_images", "baseline_outcome", "split"])
        for case in cases:
            writer.writerow(
                [case.case_id, case.mmmu_id, case.subject, case.n_images, case.outcome, assignment[case.case_id]]
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Create the stratified MMMU validation development split.")
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    cfg = tomllib.loads(args.config.read_text())
    root = args.config.resolve().parents[1]

    rows = fetch_multiple_choice_rows(cfg["metadata"]["dataset"], cfg["metadata"]["revision"])
    report = json.loads((root / cfg["inputs"]["single_pass_report"]).read_text())
    with (root / cfg["inputs"]["vote_answers"]).open() as stream:
        votes = list(csv.DictReader(stream))

    cases = build_cases(rows, hosted_image_counts(report), votes)
    assignment = allocate(cases, cfg["split"]["seed"], cfg["split"]["development_cases"])
    write_split(args.output, cases, assignment)
    for (outcome, split), count in sorted(Counter((case.outcome, assignment[case.case_id]) for case in cases).items()):
        LOGGER.info("%s %s: %d", outcome, split, count)


if __name__ == "__main__":
    main()
