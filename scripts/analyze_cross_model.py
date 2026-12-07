"""Replay votes across models on the answers recorded in their banks.

A policy is a sequence of models to call. Each recorded call is independent, so the policy is
evaluated by enumerating the samples each model could have returned, without replacement, and
averaging accuracy, calls and cost. A vote tie goes to the earliest call.
"""

from __future__ import annotations

import argparse
import json
import logging
import tomllib
from collections import Counter
from itertools import combinations, permutations, product
from pathlib import Path
from statistics import fmean
from typing import TYPE_CHECKING, Any

from scripts.analyze_answer_bank import Question, mean_outcome, read_calls, scored
from scripts.analyze_vote_budget import first_agreement, paired_interval
from scripts.mmmu_source import Source

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.analyze_vote_budget import Outcome

LOGGER = logging.getLogger(__name__)


def sequence_outcome(question: Question, sequence: Sequence[str], *, stop_at_agreement: bool) -> Outcome:
    """Call the models in `sequence` order, optionally stopping once one letter has two votes."""
    counts = Counter(sequence)
    outcomes = []
    for picks in product(*(permutations(question.calls[model], count) for model, count in counts.items())):
        queues = {model: iter(chosen) for model, chosen in zip(counts, picks, strict=True)}
        calls = [next(queues[model]) for model in sequence]
        used = calls[: first_agreement([call.answer for call in calls])] if stop_at_agreement else calls
        outcomes.append(scored(question, used))
    return mean_outcome(outcomes)


def agreement(questions: list[Question], first: str, second: str) -> dict[str, float]:
    """Over every pair of one sample from each model: how often they agree, and who is right."""
    pairs = [(q.gold, a.answer, b.answer) for q in questions for a, b in product(q.calls[first], q.calls[second])]
    agreeing = [(gold, a) for gold, a, b in pairs if a == b]
    differing = [(gold, a, b) for gold, a, b in pairs if a != b]
    return {
        "share_agreeing": len(agreeing) / len(pairs),
        "accuracy_when_agreeing": fmean(a == gold for gold, a in agreeing),
        f"{first}_accuracy_when_differing": fmean(a == gold for gold, a, _ in differing),
        f"{second}_accuracy_when_differing": fmean(b == gold for gold, _, b in differing),
    }


def ceilings(questions: list[Question], models: Sequence[str]) -> dict[str, float]:
    """The share of questions that some recorded sample answers correctly."""
    result = {model: fmean(any(c.answer == q.gold for c in q.calls[model]) for q in questions) for model in models}
    result["any model"] = fmean(any(c.answer == q.gold for m in models for c in q.calls[m]) for q in questions)
    return result


def load_questions(cfg: dict[str, Any]) -> list[Question]:
    """The questions that every model answered at the configured view, `samples` times unless it names its own."""
    calls = {model: read_calls([Path(spec["table"])])[0] for model, spec in cfg["models"].items()}
    expected = {model: spec.get("samples", cfg["samples"]) for model, spec in cfg["models"].items()}
    complete = set.intersection(
        *({i for i, views in table.items() if len(views[cfg["view"]]) == expected[m]} for m, table in calls.items())
    )
    rows: dict[str, dict[str, Any]] = {}
    for part in cfg["questions"]:
        source = Source(part["dataset"], part["revision"])
        rows |= source.rows(i for i in complete if i.startswith(part["split"] + "_"))
    return [
        Question(i, rows[i]["answer"], {model: tuple(calls[model][i][cfg["view"]]) for model in calls})
        for i in sorted(complete)
    ]


def analyze(questions: list[Question], cfg: dict[str, Any]) -> dict[str, Any]:
    """Every configured policy against one model alone, called as often and under the same rule.

    The baselines are `analysis.baselines`, by default the first model.
    """
    models = list(cfg["models"])
    resamples, seed = cfg["analysis"]["bootstrap_samples"], cfg["analysis"]["bootstrap_seed"]
    first, *others = cfg["analysis"].get("baselines", models[:1])
    rows: dict[str, Any] = {}
    for rule, sequences in cfg["policies"].items():
        for sequence in sequences:
            stop = rule == "until_agreement"
            outcomes = [sequence_outcome(q, sequence, stop_at_agreement=stop) for q in questions]
            row: dict[str, Any] = {
                "accuracy": fmean(o.accuracy for o in outcomes),
                "calls_per_question": fmean(o.calls for o in outcomes),
                "cost_per_question_usd": fmean(o.cost for o in outcomes),
            }
            for model in (first, *others):
                alone = [sequence_outcome(q, model * len(sequence), stop_at_agreement=stop) for q in questions]
                diffs = [a.accuracy - b.accuracy for a, b in zip(outcomes, alone, strict=True)]
                gain = f"gain_over_{model * len(sequence)}"
                row[gain] = fmean(diffs)
                row["gain_95ci" if model == first else f"{gain}_95ci"] = list(paired_interval(diffs, resamples, seed))
            rows[f"{rule} {sequence}"] = row
    pairs = list(combinations(models, 2))
    further = {a + b: agreement(questions, a, b) for a, b in pairs[1:]}
    return {
        "questions": len(questions),
        "ceilings": ceilings(questions, models),
        "agreement": agreement(questions, *pairs[0]),
        **({"further_agreement": further} if further else {}),
        "policies": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay cross-model votes on recorded answers.")
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    cfg = tomllib.loads(args.config.read_text())
    summary = analyze(load_questions(cfg), cfg)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=2) + "\n")
    LOGGER.info("%s", json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
