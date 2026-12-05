from __future__ import annotations

import argparse
import contextlib
import io
import json
import logging
import tomllib
from collections import Counter
from importlib.metadata import version
from pathlib import Path
from typing import Any

import screamingface as sf
from screamingface.events import Span, Started

LOGGER = logging.getLogger(__name__)
PROGRESS_INTERVAL = 50


def save_report(report: sf.Report, output: Path) -> dict[str, object]:
    report.export(output / "report.json")
    candidate = report.candidates.only
    (output / "recipe.url4").write_text(f"{candidate.url4}\n")
    summary: dict[str, object] = {
        "benchmark": report.benchmark.id,
        "revision": report.benchmark.revision,
        "run_id": candidate.run_id,
        "trace_id": candidate.trace_id,
        "case_count": report.case_count,
        "statuses": dict(Counter(case.status for case in candidate.cases)),
        "finish_reasons": dict(Counter(case.finish_reason or "unknown" for case in candidate.cases)),
        "accuracy": candidate.score,
        "coverage": candidate.coverage,
        "duration_ms": report.duration_ms,
        "usage": candidate.usage.to_dict(),
        "run_cost_status": candidate.run_cost_status,
        "cache_hits": candidate.cache_hits,
        "capture_status": candidate.capture_status,
        "capture_partial_reasons": candidate.capture_partial_reasons,
        "pinned_cache": candidate.pinned_cache,
    }
    write_json(output / "summary.json", summary)
    return summary


def write_json(path: Path, payload: dict[str, object]) -> None:
    path.write_text(json.dumps(payload, indent=2) + "\n")


def validate_benchmark(client: sf.Client, cfg: dict[str, Any]) -> None:
    benchmark = client.benchmarks.get(cfg["id"])
    if (benchmark.revision, benchmark.case_count) != (cfg["revision"], cfg["case_count"]):
        msg = f"Unexpected hosted benchmark revision or count: {benchmark.revision}, {benchmark.case_count}"
        raise ValueError(msg)


def build_candidate(cfg: dict[str, Any]) -> sf.Recipe:
    model = sf.Model(cfg["model"], prompt=cfg["prompt"], params=cfg["params"])
    if "resampling" not in cfg:
        return model

    resampling = cfg["resampling"]
    seeds = resampling["seeds"]
    members = sf.samples(model, n=len(seeds), seeds=seeds)
    extract = sf.Extract("regex", pattern=resampling["answer_pattern"], group=1, ignore_case=True)
    return sf.Fusion(members, name=resampling["name"], synthesizer=sf.Vote(over=extract, normalize="text"))


def run(client: sf.Client, cfg: dict[str, Any], output: Path) -> sf.Report:
    benchmark = cfg["benchmark"]
    validate_benchmark(client, benchmark)
    if client.connections.get("openrouter").status != "connected":
        msg = "Hosted OpenRouter connection is not available"
        raise ValueError(msg)

    provider_spans = 0
    with (output / "events.jsonl").open("w") as stream:

        def observe(event: object) -> None:
            nonlocal provider_spans
            if isinstance(event, Started):
                write_json(output / "started.json", {"run_id": event.run_id, "started_at": event.timestamp.isoformat()})
                (output / "recipe.url4").write_text(f"{event.url4}\n")
                LOGGER.info("Engine run %s started.", event.run_id)
            elif isinstance(event, Span) and event.provider:
                provider_spans += 1
                record = {
                    "run_id": event.run_id,
                    "provider": event.provider,
                    "model": event.response_model,
                    "sequence": event.sequence,
                    "input_tokens": event.input_tokens,
                    "output_tokens": event.output_tokens,
                    "finish_reasons": event.finish_reasons,
                    "cache_status": event.cache_status,
                    "started_at": event.start.isoformat() if event.start else None,
                    "completed_at": event.end.isoformat() if event.end else None,
                }
                stream.write(json.dumps(record) + "\n")
                stream.flush()
                if provider_spans == 1 or provider_spans % PROGRESS_INTERVAL == 0:
                    LOGGER.info("Observed %d provider spans.", provider_spans)

        case_ids = benchmark.get("case_ids")
        case_count = benchmark["case_count"] if case_ids is None else len(case_ids)
        LOGGER.info("Submitting %d hosted cases with capture enabled.", case_count)
        return client.evaluate(
            build_candidate(cfg),
            benchmark=benchmark["id"],
            cases=case_ids,
            capture=cfg["execution"]["capture"],
            use_cache=cfg["execution"]["use_cache"],
            on_event=observe,
            progress=False,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the pinned hosted MMMU validation baseline.")
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    config_text = args.config.read_text()
    cfg = tomllib.loads(config_text)
    if version("screamingface") != cfg["screamingface_version"]:
        parser.error("Use the ScreamingFace SDK version pinned in the configuration.")
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "config.toml").write_text(config_text)
    try:
        with sf.Client(engine_url=cfg["engine"]) as client:
            LOGGER.info("Complete sign-in with the grant account if prompted.")
            with contextlib.redirect_stdout(io.StringIO()):
                client.login(timeout=300)
            report = run(client, cfg, args.output)
    except sf.ScreamingFaceError as error:
        write_json(args.output / "error.json", {"code": error.code, "status": error.status, "trace_id": error.trace_id})
        if isinstance(error, sf.ExecutionError) and error.partial_report is not None:
            error.partial_report.export(args.output / "partial-report.json")
        msg = f"ScreamingFace returned {error.code}. Trace: {error.trace_id}"
        raise SystemExit(msg) from None
    summary = save_report(report, args.output)
    LOGGER.info("%s", json.dumps(summary))


if __name__ == "__main__":
    main()
