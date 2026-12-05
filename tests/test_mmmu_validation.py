from __future__ import annotations

import json
import tomllib
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import Mock

import pytest
import screamingface as sf
from screamingface.events import Started
from scripts.run_mmmu_validation import run

if TYPE_CHECKING:
    from typing import Any


def configuration(name: str = "mmmu-validation-gemini-flash-single-pass-2026-11-13") -> dict[str, Any]:
    path = Path(__file__).resolve().parents[1] / "experiments" / f"{name}.toml"
    return tomllib.loads(path.read_text())


@pytest.mark.parametrize(
    ("name", "max_tokens", "case_ids"),
    [
        ("mmmu-validation-gemini-flash-single-pass-2026-11-13", 1024, None),
        (
            "mmmu-validation-gemini-flash-truncated-4096-2026-11-15",
            4096,
            [15, 22, 61, 73, 82, 221, 261, 385, 399, 403, 426, 594, 660, 665, 681],
        ),
    ],
)
def test_runs_pinned_cases_with_capture(
    tmp_path: Path,
    name: str,
    max_tokens: int,
    case_ids: list[int] | None,
) -> None:
    cfg = configuration(name)
    client = Mock(spec=sf.Client, benchmarks=Mock(), connections=Mock())
    client.benchmarks.get.return_value = Mock(revision="5b008891134ef4c1", case_count=847)
    client.connections.get.return_value = Mock(status="connected")

    assert run(client, cfg, tmp_path) is client.evaluate.return_value
    client.evaluate.assert_called_once()
    model = client.evaluate.call_args.args[0]
    options = client.evaluate.call_args.kwargs
    assert model.model == "openrouter/google/gemini-3-flash-preview"
    assert dict(model.params) == {"temperature": 0, "max_tokens": max_tokens}
    assert options["benchmark"] == "inspect-mmmu_multiple_choice"
    assert "limit" not in options
    assert options["cases"] == case_ids
    assert options["capture"] is True
    assert options["use_cache"] is False


def test_revision_mismatch_prevents_inference(tmp_path: Path) -> None:
    client = Mock(spec=sf.Client, benchmarks=Mock())
    client.benchmarks.get.return_value = Mock(revision="different-revision", case_count=847)

    with pytest.raises(ValueError, match="Unexpected hosted benchmark"):
        run(client, configuration(), tmp_path)
    client.evaluate.assert_not_called()


def test_runs_four_samples_and_votes_on_the_full_benchmark(tmp_path: Path) -> None:
    cfg = configuration("mmmu-validation-gemini-flash-same-image-vote-2026-11-17")
    client = Mock(spec=sf.Client, benchmarks=Mock(), connections=Mock())
    client.benchmarks.get.return_value = Mock(revision="5b008891134ef4c1", case_count=847)
    client.connections.get.return_value = Mock(status="connected")

    assert run(client, cfg, tmp_path) is client.evaluate.return_value

    client.evaluate.assert_called_once()
    fanout, vote = client.evaluate.call_args.args[0].steps
    assert isinstance(fanout, sf.Fanout)
    assert isinstance(vote, sf.Vote)
    assert fanout.quorum == "all"
    for seed, member in enumerate(fanout.members):
        assert isinstance(member, sf.Model)
        assert member.model == cfg["model"]
        assert member.prompt == cfg["prompt"]
        assert dict(member.params) == {"seed": seed, "temperature": 0.7, "max_tokens": 4096}
    assert len(fanout.members) == 4
    assert isinstance(vote.over, sf.Extract)
    assert vote.over.args["pattern"] == cfg["resampling"]["answer_pattern"]
    assert vote.normalize == "text"
    options = client.evaluate.call_args.kwargs
    assert options["benchmark"] == "inspect-mmmu_multiple_choice"
    assert options["cases"] is None
    assert options["capture"] is True
    assert options["use_cache"] is False

    timestamp = datetime(2026, 11, 17, tzinfo=UTC)
    options["on_event"](Started("event-1", "run-1", 1, timestamp, "engine", url4="(example)!''"))
    assert json.loads((tmp_path / "started.json").read_text()) == {
        "run_id": "run-1",
        "started_at": timestamp.isoformat(),
    }
    assert (tmp_path / "recipe.url4").read_text() == "(example)!''\n"
