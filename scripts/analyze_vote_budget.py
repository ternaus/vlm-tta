"""Replay the recorded four-call same-image vote at smaller and adaptive budgets.

Every call of the recorded vote is independent, so any subset or ordering of its four answers is
what that smaller or sequential policy would have returned, at the recorded cost of the calls it
uses. The analysis covers one part of the development/held-out split.

`extract` reads the hosted report into a per-call table; `analyze` reads that table.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import re
import tomllib
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
from functools import partial
from itertools import permutations
from pathlib import Path
from statistics import fmean
from typing import TYPE_CHECKING, Any

import numpy as np

from scripts.mmmu_source import Source

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

LOGGER = logging.getLogger(__name__)
SAMPLES = 4
CALL_FIELDS = ["case_id", "sample", "answer", "cost_usd", "input_tokens", "output_tokens", "provider_latency_ms"]


@dataclass(frozen=True)
class Call:
    answer: str
    cost: float


@dataclass(frozen=True)
class Case:
    case_id: str
    gold: str
    calls: tuple[Call, ...]


@dataclass(frozen=True)
class Outcome:
    accuracy: float
    calls: float
    cost: float


def vote(answers: Sequence[str]) -> str:
    """The most frequent valid answer; a tie goes to the earliest answer among the leaders."""
    valid = [answer for answer in answers if answer]
    if not valid:
        return ""
    counts = Counter(valid)
    lead = max(counts.values())
    return next(answer for answer in valid if counts[answer] == lead)


def first_agreement(answers: Sequence[str]) -> int:
    """Calls used when calling stops as soon as one answer has two votes."""
    seen: set[str] = set()
    for used, answer in enumerate(answers, start=1):
        if answer and answer in seen:
            return used
        seen.add(answer)
    return len(answers)


def pair_then_all(answers: Sequence[str]) -> int:
    """Calls used when two agreeing valid answers stop, and otherwise every call runs."""
    return 2 if answers[0] and answers[0] == answers[1] else len(answers)


def fixed(calls: int) -> Callable[[Sequence[str]], int]:
    return lambda _: calls


def replay(case: Case, policy: Callable[[Sequence[str]], int]) -> Outcome:
    """Average one case over every order of its recorded calls."""
    results = []
    for order in permutations(case.calls):
        used = order[: policy([call.answer for call in order])]
        correct = vote([call.answer for call in used]) == case.gold
        results.append(Outcome(float(correct), len(used), sum(call.cost for call in used)))
    return Outcome(*(fmean(getattr(r, name) for r in results) for name in ("accuracy", "calls", "cost")))


def subset_vote(case: Case, size: int) -> Outcome:
    """Average a fixed-size vote over every ordered choice of that many recorded calls.

    Order matters only through the tie rule, so this agrees with `replay` of the same size.
    """
    results = [
        Outcome(
            float(vote([call.answer for call in chosen]) == case.gold),
            size,
            sum(call.cost for call in chosen),
        )
        for chosen in permutations(case.calls, size)
    ]
    return Outcome(*(fmean(getattr(r, name) for r in results) for name in ("accuracy", "calls", "cost")))


def pattern(case: Case) -> str:
    """The vote shape, such as `4`, `3-1` or `2-1-1`, and whether the four-call vote is correct."""
    counts = sorted(Counter(call.answer for call in case.calls).values(), reverse=True)
    shape = "-".join(map(str, counts))
    return f"{shape} {'correct' if vote([call.answer for call in case.calls]) == case.gold else 'wrong'}"


def paired_interval(diffs: list[float], samples: int, seed: int) -> tuple[float, float]:
    """95% percentile bootstrap interval of the mean paired difference, resampling cases."""
    values = np.asarray(diffs)
    picks = np.random.default_rng(seed).integers(0, len(values), size=(samples, len(values)))
    low, high = np.quantile(values[picks].mean(axis=1), [0.025, 0.975])
    return float(low), float(high)


def extract(report: dict[str, Any], answers: dict[str, dict[str, str]]) -> list[dict[str, str]]:
    """One row per recorded call, checked against the extracted answers of the vote."""
    pattern_ = re.compile(r"\bANSWER:\s*([A-J])\b", re.IGNORECASE)
    rows = []
    for case in report["candidates"][0]["cases"]:
        case_id = str(case["case_id"])
        operations = {operation["operation_id"]: operation for operation in case["operations"]}
        for sample in range(SAMPLES):
            operation = operations[f"op_model_{sample + 1}"]
            letters = pattern_.findall(operation["output"] or "")
            answer = letters[-1].upper() if letters else ""
            if answer != answers[case_id][f"seed_{sample}_answer"]:
                msg = f"Case {case_id} sample {sample}: report answer {answer!r} differs from the answer table"
                raise ValueError(msg)
            usage = operation["accounting"]["usage"]
            rows.append(
                {
                    "case_id": case_id,
                    "sample": str(sample),
                    "answer": answer,
                    "cost_usd": usage["cost_usd"],
                    "input_tokens": str(usage["input_tokens"]),
                    "output_tokens": str(usage["output_tokens"]),
                    "provider_latency_ms": str(operation["accounting"]["provider_latency_ms"]),
                }
            )
    return rows


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def load_cases(cfg: dict[str, Any]) -> list[Case]:
    inputs = cfg["inputs"]
    split = {row["case_id"]: row for row in read_csv(Path(inputs["split_cases"]))}
    chosen = sorted((cid for cid, row in split.items() if row["split"] == cfg["analysis"]["part"]), key=int)
    gold_source = Source(cfg["gold"]["dataset"], cfg["gold"]["revision"])
    rows = gold_source.rows(split[cid]["mmmu_id"] for cid in chosen)
    calls: dict[str, list[Call]] = {}
    for row in read_csv(Path(inputs["calls"])):
        calls.setdefault(row["case_id"], []).append(Call(row["answer"], float(Decimal(row["cost_usd"]))))
    return [Case(cid, rows[split[cid]["mmmu_id"]]["answer"], tuple(calls[cid])) for cid in chosen]


def analyze(cases: list[Case], analysis: dict[str, Any]) -> dict[str, Any]:
    policies: dict[str, Callable[[Case], Outcome]] = {
        **{f"vote of {size}": partial(subset_vote, size=size) for size in range(1, SAMPLES + 1)},
        "stop at first agreement": partial(replay, policy=first_agreement),
        "stop if first two agree": partial(replay, policy=pair_then_all),
    }
    per_case = {name: [policy(case) for case in cases] for name, policy in policies.items()}
    single = [outcome.accuracy for outcome in per_case["vote of 1"]]
    summary: dict[str, Any] = {"cases": len(cases), "policies": {}}
    for name, outcomes in per_case.items():
        diffs = [o.accuracy - s for o, s in zip(outcomes, single, strict=True)]
        low, high = paired_interval(diffs, analysis["bootstrap_samples"], analysis["bootstrap_seed"])
        summary["policies"][name] = {
            "accuracy": fmean(o.accuracy for o in outcomes),
            "calls_per_case": fmean(o.calls for o in outcomes),
            "cost_per_case_usd": fmean(o.cost for o in outcomes),
            "gain_over_one_call": fmean(diffs),
            "gain_95ci": [low, high],
        }
    summary["any_call_correct"] = fmean(float(any(c.answer == case.gold for c in case.calls)) for case in cases)
    summary["vote_patterns"] = dict(sorted(Counter(pattern(case) for case in cases).items()))
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay the recorded same-image vote at other budgets.")
    commands = parser.add_subparsers(dest="command", required=True)
    extract_parser = commands.add_parser("extract", help="write the per-call table from the hosted report")
    extract_parser.add_argument("report", type=Path)
    extract_parser.add_argument("answers", type=Path)
    extract_parser.add_argument("output", type=Path)
    analyze_parser = commands.add_parser("analyze", help="replay budgets on one part of the split")
    analyze_parser.add_argument("config", type=Path)
    analyze_parser.add_argument("output", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    if args.command == "extract":
        answers = {row["case_id"]: row for row in read_csv(args.answers)}
        rows = extract(json.loads(args.report.read_text()), answers)
        with args.output.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=CALL_FIELDS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        LOGGER.info("Wrote %d calls.", len(rows))
        return

    cfg = tomllib.loads(args.config.read_text())
    summary = analyze(load_cases(cfg), cfg["analysis"])
    args.output.write_text(json.dumps(summary, indent=2) + "\n")
    LOGGER.info("%s", json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
