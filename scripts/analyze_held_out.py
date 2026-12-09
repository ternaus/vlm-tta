"""Score the frozen policies and primary comparisons of a comparison configuration.

A policy is a sequence of calls, each written `model:view`, with optional stopping once one letter
has two votes. It is replayed over every combination of the recorded samples. A call that never
answered counts as an answer with no letter. Primary comparisons get a paired sign-flip
permutation test, adjusted by Holm's step-down rule, and a paired bootstrap interval.
"""

from __future__ import annotations

import argparse
import json
import logging
import tomllib
from collections import Counter
from pathlib import Path
from statistics import fmean
from typing import TYPE_CHECKING, Any

import numpy as np

from scripts.analyze_answer_bank import Question, read_calls
from scripts.analyze_cross_model import sequence_outcome
from scripts.analyze_vote_budget import Call, paired_interval
from scripts.run_answer_bank import read_rows

if TYPE_CHECKING:
    from collections.abc import Sequence

LOGGER = logging.getLogger(__name__)
CHUNK = 10_000


def padded(found: Sequence[Call], samples: int) -> tuple[Call, ...]:
    """The recorded calls, with one answerless call for each sample that never answered."""
    if len(found) > samples:
        msg = f"{len(found)} recorded calls, more than the {samples} planned"
        raise ValueError(msg)
    return (*found, *(Call("", 0.0) for _ in range(samples - len(found))))


def listed(paths: str | list[str]) -> list[str]:
    """A model's tables: one path, or several that together hold its views."""
    return [paths] if isinstance(paths, str) else paths


def load_questions(cfg: dict[str, Any]) -> tuple[list[Question], dict[str, int]]:
    """Every configured question with its calls, and the number of unanswered calls per `model:view`."""
    keys = sorted({key for policy in cfg["policies"].values() for key in policy["calls"]})
    tables = {model: read_calls([Path(table) for table in listed(paths)])[0] for model, paths in cfg["models"].items()}
    questions = []
    missing: Counter[str] = Counter()
    for row in read_rows(cfg):
        calls = {}
        unanswered = 0
        for key in keys:
            model, view = key.split(":")
            found = tables[model].get(row["id"], {}).get(view, [])
            missing[key] += cfg["samples"] - len(found)
            unanswered += cfg["samples"] - len(found)
            calls[key] = padded(found, cfg["samples"])
        questions.append(Question(row["id"], row["answer"], calls, {"unanswered": str(unanswered)}))
    for key, count in missing.items():
        if count > cfg["max_missing_share"] * cfg["samples"] * len(questions):
            msg = f"{count} calls of {key} have no answer; finish the run before scoring it"
            raise ValueError(msg)
    return questions, {key: count for key, count in missing.items() if count}


def permutation_p(diffs: Sequence[float], samples: int, seed: int) -> float:
    """Two-sided p-value of the mean paired difference under random sign flips."""
    values = np.asarray(diffs)
    rng = np.random.default_rng(seed)
    observed = abs(values.sum()) - 1e-9
    exceeding = 0
    for start in range(0, samples, CHUNK):
        signs = rng.choice((-1.0, 1.0), size=(min(CHUNK, samples - start), len(values)))
        exceeding += int((np.abs(signs @ values) >= observed).sum())
    return (exceeding + 1) / (samples + 1)


def holm(p_values: Sequence[float]) -> list[float]:
    """Holm step-down adjusted p-values, in the given order."""
    adjusted = [0.0] * len(p_values)
    running = 0.0
    for rank, index in enumerate(sorted(range(len(p_values)), key=p_values.__getitem__)):
        running = max(running, min(1.0, (len(p_values) - rank) * p_values[index]))
        adjusted[index] = running
    return adjusted


def compare(questions: list[Question], cfg: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Every policy's accuracy, calls and cost, and the primary comparisons."""
    settings = cfg["analysis"]
    outcomes = {
        name: [sequence_outcome(q, policy["calls"], stop_at_agreement=policy.get("stop", False)) for q in questions]
        for name, policy in cfg["policies"].items()
    }
    policies = {
        name: {
            "accuracy": fmean(o.accuracy for o in scored),
            "calls_per_question": fmean(o.calls for o in scored),
            "cost_per_question_usd": fmean(o.cost for o in scored),
        }
        for name, scored in outcomes.items()
    }
    primary: dict[str, dict[str, Any]] = {}
    for name, (policy, baseline) in cfg["primary"].items():
        diffs = [a.accuracy - b.accuracy for a, b in zip(outcomes[policy], outcomes[baseline], strict=True)]
        primary[name] = {
            "difference": fmean(diffs),
            "ci95": list(paired_interval(diffs, settings["bootstrap_samples"], settings["bootstrap_seed"])),
            "p": permutation_p(diffs, settings["permutation_samples"], settings["permutation_seed"]),
        }
    for row, adjusted in zip(primary.values(), holm([row["p"] for row in primary.values()]), strict=True):
        row["p_holm"] = adjusted
    return policies, primary


def analyze(questions: list[Question], missing: dict[str, int], cfg: dict[str, Any]) -> dict[str, Any]:
    """The comparison on all questions, and again without the questions that lack any answer."""
    policies, primary = compare(questions, cfg)
    complete = [q for q in questions if q.tags["unanswered"] == "0"]
    return {
        "questions": len(questions),
        "unanswered_calls": missing,
        "policies": policies,
        "primary": primary,
        "complete_cases": {"questions": len(complete), "primary": compare(complete, cfg)[1]},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Score the frozen held-out comparison.")
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    cfg = tomllib.loads(args.config.read_text())
    summary = analyze(*load_questions(cfg), cfg)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=2) + "\n")
    LOGGER.info("%s", json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
