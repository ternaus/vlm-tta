"""Compare candidate third models with the two banked models on the pilot's sampled questions.

Each candidate has one recorded answer per question and each bank has several, so a vote that
includes a candidate averages over the bank samples that could have joined it.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import tomllib
from pathlib import Path
from statistics import fmean, median
from typing import TYPE_CHECKING, Any

from scripts.analyze_cross_model import agreement, ceilings, load_questions, sequence_outcome
from scripts.analyze_vote_budget import paired_interval

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.analyze_answer_bank import Question

LOGGER = logging.getLogger(__name__)
# Three-call votes with the candidate; a three-way split goes to the first model.
VOTES = (("gemini", "haiku", "candidate"), ("gemini", "gemini", "candidate"))


def accuracies(questions: list[Question], sequence: Sequence[str]) -> list[float]:
    return [sequence_outcome(question, sequence, stop_at_agreement=False).accuracy for question in questions]


def gain(first: list[float], second: list[float], analysis: dict[str, Any]) -> dict[str, Any]:
    diffs = [a - b for a, b in zip(first, second, strict=True)]
    interval = paired_interval(diffs, analysis["bootstrap_samples"], analysis["bootstrap_seed"])
    return {"difference": fmean(diffs), "difference_95ci": list(interval)}


def assess(questions: list[Question], analysis: dict[str, Any]) -> dict[str, Any]:
    """One candidate against Gemini alone, and Gemini-led votes that include it."""
    alone = accuracies(questions, ["candidate"])
    gemini = accuracies(questions, ["gemini"])
    three_gemini = accuracies(questions, ["gemini"] * 3)
    votes = {
        " ".join(vote): {"accuracy": fmean(scores)} | gain(scores, three_gemini, analysis)
        for vote in VOTES
        for scores in [accuracies(questions, vote)]
    }
    return {
        "questions": len(questions),
        "accuracy": fmean(alone),
        "gemini_accuracy": fmean(gemini),
        "against_gemini": gain(alone, gemini, analysis),
        "agreement": agreement(questions, "gemini", "candidate"),
        "gemini_or_candidate_ceiling": ceilings(questions, ["gemini", "candidate"])["any model"],
        "votes_against_three_gemini": votes,
    }


def usage(table: Path) -> dict[str, float]:
    with table.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    return {
        "cost_per_call_usd": fmean(float(row["cost_usd"]) for row in rows),
        "median_wall_seconds": median(float(row["wall_seconds"]) for row in rows),
        "median_completion_tokens": median(int(row["completion_tokens"]) for row in rows),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare candidate third models on the pilot questions.")
    parser.add_argument("config", type=Path)
    parser.add_argument("results", type=Path, help="holds one directory with calls.csv per candidate")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    cfg = tomllib.loads(args.config.read_text())
    summary = {}
    for name in cfg["candidates"]:
        table = args.results / name / "calls.csv"
        models = cfg["reference"] | {"candidate": {"table": table, "samples": 1}}
        questions = load_questions(cfg | {"view": "original", "samples": cfg["bank_samples"], "models": models})
        summary[name] = assess(questions, cfg["analysis"]) | usage(table)
    args.output.write_text(json.dumps(summary, indent=2) + "\n")
    LOGGER.info("%s", json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
