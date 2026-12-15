"""Replay the answer bank: views, votes, fixed-view TTA and disagreement-triggered TTA.

Every recorded call is independent, so each policy is evaluated by enumerating the recorded
samples it could have drawn and averaging accuracy and cost over them. Votes break ties by the
policy's view order, original first.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import logging
import tomllib
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from functools import partial
from itertools import combinations, permutations, product
from pathlib import Path
from statistics import fmean
from typing import TYPE_CHECKING, Any, TextIO

from PIL import Image

from scripts.analyze_vote_budget import Call, Outcome, first_agreement, paired_interval, vote
from scripts.mmmu_source import BENCHMARK_EDGE, MAX_IMAGES, Source

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

LOGGER = logging.getLogger(__name__)
ORIGINAL = "original"


@dataclass(frozen=True)
class Question:
    mmmu_id: str
    gold: str
    calls: dict[str, tuple[Call, ...]]
    tags: dict[str, str] = field(default_factory=dict)


def mean_outcome(outcomes: Iterable[Outcome]) -> Outcome:
    listed = list(outcomes)
    return Outcome(*(fmean(getattr(o, name) for o in listed) for name in ("accuracy", "calls", "cost")))


def scored(question: Question, used: Sequence[Call]) -> Outcome:
    correct = vote([call.answer for call in used]) == question.gold
    return Outcome(float(correct), len(used), sum(call.cost for call in used))


def same_view_vote(question: Question, view: str, size: int) -> Outcome:
    """A vote of `size` samples of one view, over every ordered choice of samples."""
    return mean_outcome(scored(question, chosen) for chosen in permutations(question.calls[view], size))


def view_vote(question: Question, views: Sequence[str]) -> Outcome:
    """A vote over one sample of each view, in view order, over every choice of samples."""
    return mean_outcome(scored(question, chosen) for chosen in product(*(question.calls[v] for v in views)))


def escalation(question: Question, views: Sequence[str]) -> Outcome:
    """Call the views in order, stopping once one answer has two votes."""
    outcomes = []
    for chosen in product(*(question.calls[v] for v in views)):
        used = chosen[: first_agreement([call.answer for call in chosen])]
        outcomes.append(scored(question, used))
    return mean_outcome(outcomes)


def same_view_escalation(question: Question, view: str) -> Outcome:
    """Call samples of one view, stopping once one answer has two votes, over every order."""
    outcomes = []
    for order in permutations(question.calls[view]):
        used = order[: first_agreement([call.answer for call in order])]
        outcomes.append(scored(question, used))
    return mean_outcome(outcomes)


def policies(views: Sequence[str], samples: int) -> dict[str, Callable[[Question], Outcome]]:
    """Every replayed policy by name; the first is one call to the original view."""
    others = others_of(views)
    named: dict[str, Callable[[Question], Outcome]] = {}
    for view in views:
        for size in range(1, samples + 1):
            named[f"{view} x{size}"] = partial(same_view_vote, view=view, size=size)
    for size in range(2, len(views) + 1):
        for chosen in combinations(views, size):
            named["vote " + "+".join(chosen)] = partial(view_vote, views=chosen)
    for view in views:
        named[f"{view} until agreement"] = partial(same_view_escalation, view=view)
    for order in permutations(others) if others else []:
        named["original then " + ">".join(order) + " until agreement"] = partial(escalation, views=(ORIGINAL, *order))
    return named


def others_of(views: Sequence[str]) -> list[str]:
    return [view for view in views if view != ORIGINAL]


def comparisons(views: Sequence[str], samples: int) -> list[tuple[str, str]]:
    """Matched-cost and matched-strategy pairs: (policy, baseline)."""
    others = others_of(views)
    pairs = [(f"{view} x1", f"{ORIGINAL} x1") for view in others]
    pairs.append((f"{ORIGINAL} until agreement", f"{ORIGINAL} x1"))
    if 1 < len(views) <= samples:
        pairs.append(("vote " + "+".join(views), f"{ORIGINAL} x{len(views)}"))
    if others:
        pairs.append((f"{ORIGINAL} then " + ">".join(others) + " until agreement", f"{ORIGINAL} until agreement"))
    return pairs


def focus(views: Sequence[str], samples: int) -> list[str]:
    """The policies whose accuracy is reported within each question group."""
    names = [f"{ORIGINAL} x1", f"{ORIGINAL} until agreement", *(f"{view} x1" for view in others_of(views))]
    return [*names, "vote " + "+".join(views)] if 1 < len(views) <= samples else names


def ceilings(questions: list[Question]) -> dict[str, float]:
    result = {
        view: fmean(float(any(c.answer == q.gold for c in q.calls[view])) for q in questions)
        for view in questions[0].calls
    }
    result["any view"] = fmean(
        float(any(c.answer == q.gold for calls in q.calls.values() for c in calls)) for q in questions
    )
    return result


def open_table(table: Path) -> TextIO:
    """The table, or its committed `.gz` copy when it is too large to commit as is."""
    if table.exists():
        return table.open(newline="")
    return gzip.open(table.with_name(f"{table.name}.gz"), "rt", newline="")


def read_calls(tables: Sequence[Path]) -> tuple[dict[str, dict[str, list[Call]]], set[tuple[str, str]]]:
    """Every call by question and view, and the (question, view) pairs whose views added crops."""
    calls: dict[str, dict[str, list[Call]]] = defaultdict(lambda: defaultdict(list))
    cropped: set[tuple[str, str]] = set()
    for table in tables:
        with open_table(table) as stream:
            for row in csv.DictReader(stream):
                calls[row["mmmu_id"]][row["view"]].append(Call(row["answer"], float(Decimal(row["cost_usd"] or 0))))
                if int(row.get("crops") or 0) > 0:
                    cropped.add((row["mmmu_id"], row["view"]))
    return calls, cropped


def crop_tags(mmmu_id: str, views: Sequence[str], cropped: set[tuple[str, str]]) -> dict[str, str]:
    """For each view, whether it added any crop to the question."""
    return {f"{view} crops": "added" if (mmmu_id, view) in cropped else "none" for view in views}


def load_questions(cfg: dict[str, Any], tables: Sequence[Path], views: Sequence[str]) -> list[Question]:
    """The questions with every sample of every view in `views`, across the tables."""
    calls, cropped = read_calls(tables)
    rows: dict[str, dict[str, Any]] = {}
    for part in cfg["questions"]:
        source = Source(part["dataset"], part["revision"])
        rows |= source.rows(mmmu_id for mmmu_id in calls if mmmu_id.startswith(part["split"] + "_"))
    expected = cfg["execution"]["samples"]
    complete = [i for i, by_view in calls.items() if all(len(by_view[view]) == expected for view in views)]
    if len(complete) < len(calls):
        LOGGER.warning("%d of %d questions lack some calls and are left out.", len(calls) - len(complete), len(calls))
    return [
        Question(
            i,
            rows[i]["answer"],
            {view: tuple(calls[i][view]) for view in views},
            tags(rows[i]) | crop_tags(i, views, cropped),
        )
        for i in sorted(complete)
    ]


def tags(row: dict[str, Any]) -> dict[str, str]:
    """Question traits that views might interact with."""
    images = [row[f"image_{n}"]["bytes"] for n in range(1, MAX_IMAGES + 1) if row[f"image_{n}"]]
    largest = max(max(Image.open(io.BytesIO(image)).size) for image in images)
    return {
        "part": row["id"].split("_", 1)[0],
        "images": "one" if len(images) == 1 else "several",
        "source": f"larger than {BENCHMARK_EDGE} px" if largest > BENCHMARK_EDGE else f"within {BENCHMARK_EDGE} px",
    }


def groups(questions: list[Question], per_question: dict[str, list[Outcome]], focused: Sequence[str]) -> dict[str, Any]:
    """Accuracy of the focus policies within each value of each question tag."""
    result: dict[str, Any] = {}
    for tag in questions[0].tags:
        values = sorted({q.tags[tag] for q in questions})
        if len(values) == 1:
            continue
        for value in values:
            members = [i for i, q in enumerate(questions) if q.tags[tag] == value]
            result[f"{tag}: {value}"] = {"questions": len(members)} | {
                name: fmean(per_question[name][i].accuracy for i in members) for name in focused
            }
    return result


def analyze(questions: list[Question], views: Sequence[str], samples: int, analysis: dict[str, Any]) -> dict[str, Any]:
    named = policies(views, samples)
    per_question = {name: [policy(q) for q in questions] for name, policy in named.items()}
    reference = [o.accuracy for o in per_question[f"{ORIGINAL} x1"]]
    rows = {}
    for name, outcomes in per_question.items():
        diffs = [o.accuracy - r for o, r in zip(outcomes, reference, strict=True)]
        low, high = paired_interval(diffs, analysis["bootstrap_samples"], analysis["bootstrap_seed"])
        rows[name] = {
            "accuracy": fmean(o.accuracy for o in outcomes),
            "calls_per_question": fmean(o.calls for o in outcomes),
            "cost_per_question_usd": fmean(o.cost for o in outcomes),
            "gain_over_one_original_call": fmean(diffs),
            "gain_95ci": [low, high],
        }
    versus = {}
    for name, baseline in comparisons(views, samples):
        diffs = [a.accuracy - b.accuracy for a, b in zip(per_question[name], per_question[baseline], strict=True)]
        low, high = paired_interval(diffs, analysis["bootstrap_samples"], analysis["bootstrap_seed"])
        cost = fmean(o.cost for o in per_question[name]) - fmean(o.cost for o in per_question[baseline])
        versus[f"{name} vs {baseline}"] = {"gain": fmean(diffs), "gain_95ci": [low, high], "extra_cost_usd": cost}
    return {
        "questions": len(questions),
        "ceilings": ceilings(questions),
        "policies": rows,
        "comparisons": versus,
        "groups": groups(questions, per_question, focus(views, samples)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay policies on the answer bank.")
    parser.add_argument("config", type=Path, help="the answer bank configuration")
    parser.add_argument("table", type=Path, help="the bank's calls.csv")
    parser.add_argument("output", type=Path)
    parser.add_argument("--extra-table", type=Path, action="append", default=[], help="another run's calls.csv")
    parser.add_argument("--views", help="comma-separated views to analyze, default the configuration's")
    parser.add_argument("--bootstrap-samples", type=int, default=10000)
    parser.add_argument("--bootstrap-seed", type=int, default=20261205)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    cfg = tomllib.loads(args.config.read_text())
    analysis = {"bootstrap_samples": args.bootstrap_samples, "bootstrap_seed": args.bootstrap_seed}
    views = args.views.split(",") if args.views else cfg["views"]["names"]
    samples = cfg["execution"]["samples"]
    questions = load_questions(cfg, [args.table, *args.extra_table], views)
    summary = analyze(questions, views, samples, analysis)
    args.output.write_text(json.dumps(summary, indent=2) + "\n")
    for name, row in sorted(summary["policies"].items(), key=lambda item: item[1]["cost_per_question_usd"]):
        LOGGER.info(
            "%-50s %6.2f%% %5.2f calls $%.5f %+6.2f pp",
            name,
            100 * row["accuracy"],
            row["calls_per_question"],
            row["cost_per_question_usd"],
            100 * row["gain_over_one_original_call"],
        )


if __name__ == "__main__":
    main()
