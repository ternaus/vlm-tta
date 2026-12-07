from __future__ import annotations

import argparse
import ast
import base64
import contextlib
import hashlib
import io
import json
import logging
import os
import re
import secrets
import threading
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from decimal import Decimal
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple, Protocol, cast

import httpx
import screamingface as sf
from PIL import Image
from pyarrow import parquet
from screamingface._access.auth import _AccessTokenStore, _default_caller_auth, _seed_access_tokens
from screamingface._engine.transport import Url4CloudTransport
from screamingface._evaluation.model import Candidate, _compiled_candidate, _without_cache
from screamingface.events import Span
from screamingface.operation import OperationInfo
from url4.core.quoted import quote_text

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

ENGINE = "https://fusion.screamingface.ai"
# The recorded runs used this SDK. Its private transport had a synchronous `run`, which later
# releases replaced with Run registration, so reproduce with `uv run --with screamingface==0.1.12`.
SDK_VERSION = "0.1.12"
REVISION = "876ce5cb130f7f7e290ce4d9984357737d4db5cf"
HUB = "https://huggingface.co"
SHARD = "/dev-00000-of-00001.parquet"
PROBE = "dev_Art_Theory_4"
WORKERS = 4
ARMS = (512, 1024)
EXPECTED_QUESTIONS = 141
EXPECTED_IMAGES = 149
EXPECTED_SHARDS = 30
EXPECTED_PROVIDER_SPANS = 1
PAYLOAD_LIMIT = 1024 * 1024
LOGGER = logging.getLogger(__name__)


class Case(NamedTuple):
    identifier: str
    gold: str
    letters: tuple[str, ...]
    payload: bytes
    images: list[dict[str, object]]


@dataclass(frozen=True)
class Settings:
    model: str
    instruction: str
    temperature: int
    max_tokens: int
    web_search: bool


class RunOutcome(Protocol):
    run_id: str
    trace_id: str
    result_body: str | None
    cache_hits: int
    root_usage: sf.Usage | None


class CaseTransport(Protocol):
    """The SDK 0.1.12 `Url4CloudTransport` methods that the recorded runs used."""

    def run(self, candidate: Candidate, on_event: Callable[[object], None]) -> RunOutcome: ...

    def close(self) -> None: ...


def read_settings(path: Path, edge: int) -> Settings:
    cfg = tomllib.loads(path.read_text())
    if cfg["dataset"]["revision"] != REVISION or cfg["images"]["max_long_edge_px"] != edge:
        msg = f"Unexpected dataset revision or image cap in {path}"
        raise ValueError(msg)
    generation = cfg["generation"]
    return Settings(
        f"openrouter/{cfg['model']}",
        generation["instruction"],
        generation["temperature"],
        generation["max_tokens"],
        generation["web_search"],
    )


def download_shards(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    with httpx.Client(base_url=HUB, follow_redirects=True, timeout=90) as client:
        response = client.get(f"/api/datasets/MMMU/MMMU/revision/{REVISION}")
        response.raise_for_status()
        metadata = response.json()
        subjects = [
            row["rfilename"].removesuffix(SHARD) for row in metadata["siblings"] if row["rfilename"].endswith(SHARD)
        ]
        if metadata["sha"] != REVISION or len(subjects) != EXPECTED_SHARDS:
            msg = "The pinned MMMU snapshot must contain 30 development shards"
            raise ValueError(msg)
        for subject in subjects:
            response = client.get(f"/datasets/MMMU/MMMU/resolve/{REVISION}/{subject}{SHARD}")
            response.raise_for_status()
            (directory / f"{subject}.parquet").write_bytes(response.content)


def image_part(index: int, original: bytes, edge: int) -> tuple[dict[str, object], dict[str, object]]:
    with Image.open(io.BytesIO(original)) as source, io.BytesIO() as buffer:
        image = source.convert("RGB")
        image.thumbnail((edge, edge), Image.Resampling.LANCZOS)
        image.save(buffer, format="JPEG", quality=65, optimize=True)
        jpeg = buffer.getvalue()
        uri = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")
        info = {
            "index": index,
            "source_size": source.size,
            "sent_size": image.size,
            "sha256": hashlib.sha256(jpeg).hexdigest(),
        }
    return {"type": "image_url", "image_url": {"url": uri}}, info


def prepare_case(row: dict[str, Any], edge: int) -> Case:
    indices = [index for index in range(1, 8) if row.get(f"image_{index}")]
    parts: list[dict[str, object]] = []
    images = []
    for index in indices:
        part, info = image_part(index, row[f"image_{index}"]["bytes"], edge)
        if len(indices) > 1:
            parts.append({"type": "text", "text": f"[image {index}]"})
        parts.append(part)
        images.append(info)
    options = ast.literal_eval(row["options"])
    letters = tuple(chr(65 + index) for index in range(len(options)))
    question = re.sub(r"<image\s*(\d+)>", r"[image \1]", row["question"])
    choices = "\n".join(f"{letter}) {option}" for letter, option in zip(letters, options, strict=True))
    parts.append({"type": "text", "text": f"{question}\n\n{choices}"})
    envelope = {"schema": "screamingface.candidate-input.v2", "messages": [{"role": "user", "content": parts}]}
    payload = json.dumps(envelope, separators=(",", ":")).encode()
    if len(payload) > PAYLOAD_LIMIT:
        msg = f"JSON for {row['id']} exceeds the {PAYLOAD_LIMIT}-byte limit"
        raise ValueError(msg)
    return Case(row["id"], row["answer"], letters, payload, images)


def read_cases(directory: Path) -> dict[int, list[Case]]:
    rows = [row for path in sorted(directory.glob("*.parquet")) for row in parquet.read_table(path).to_pylist()]
    selected = [
        row
        for row in rows
        if row["question_type"] == "multiple-choice" and any(row.get(f"image_{i}") for i in range(1, 8))
    ]
    arms = {edge: [prepare_case(row, edge) for row in selected] for edge in ARMS}
    for cases in arms.values():
        if (
            len({case.identifier for case in cases}) != EXPECTED_QUESTIONS
            or sum(len(case.images) for case in cases) != EXPECTED_IMAGES
        ):
            msg = "Expected the pinned 141 MMMU dev questions with 149 images"
            raise ValueError(msg)
    return arms


def payload_path(case: Case, prefix: str) -> str:
    return f"/{prefix}/{case.identifier}-{hashlib.sha256(case.payload).hexdigest()}.json"


class PayloadServer(ThreadingHTTPServer):
    def __init__(self, port: int) -> None:
        super().__init__(("127.0.0.1", port), PayloadHandler)
        self.payloads: dict[str, bytes] = {}
        self.delivered: set[str] = set()


class PayloadHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if not isinstance(self.server, PayloadServer):
            self.send_error(HTTPStatus.INTERNAL_SERVER_ERROR)
            return
        payload = self.server.payloads.get(self.path)
        if payload is None:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        # Recorded before the body leaves, so a client that has the response finds the record.
        self.server.delivered.add(self.path)
        self.wfile.write(payload)

    def log_message(self, _format: str, *args: object) -> None:
        pass


@contextlib.contextmanager
def serve(port: int) -> Iterator[PayloadServer]:
    with PayloadServer(port) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


def compile_case(case: Case, source: str, settings: Settings) -> Candidate:
    model = settings.model
    web_search = str(settings.web_search).lower()
    instruction = quote_text(settings.instruction)
    expression = (
        f"(model_1:0.0:/{model}?web_search={web_search}&temperature={settings.temperature}"
        f"&max_tokens={settings.max_tokens}&q=({source})!{instruction})!'$model_1'"
    )
    return _without_cache(
        _compiled_candidate(
            name=case.identifier,
            kind="model",
            models=(model,),
            url4=expression,
            operations=[OperationInfo(id="op_model_1", kind="model", label=model)],
        )
    )


def record_span(span: Span) -> dict[str, object]:
    return {
        "provider": span.provider,
        "request_model": span.request_model,
        "response_model": span.response_model,
        "seconds": (span.end - span.start).total_seconds() if span.end and span.start else None,
        "finish_reasons": span.finish_reasons,
        "cache_status": span.cache_status,
        "input_tokens": span.input_tokens,
    }


def score(answer: str, case: Case) -> str | None:
    matches = re.findall(r"\bANSWER\s*:\s*([A-Z])\b", answer, re.IGNORECASE)
    prediction = matches[-1].upper() if matches else None
    return prediction if prediction in case.letters else None


def evaluate(transport: CaseTransport, case: Case, source: str, settings: Settings) -> dict[str, Any]:
    candidate = compile_case(case, source, settings)
    spans: list[dict[str, object]] = []

    def on_event(event: object) -> None:
        if isinstance(event, Span) and event.provider:
            spans.append(record_span(event))

    started = time.monotonic()
    record: dict[str, Any] = {
        "id": case.identifier,
        "gold": case.gold,
        "images": case.images,
        "payload_sha256": hashlib.sha256(case.payload).hexdigest(),
        "settings": asdict(settings),
        "provider_spans": spans,
    }
    try:
        outcome = transport.run(candidate, on_event)
    except sf.ScreamingFaceError as error:
        record.update(error=error.code, trace_id=error.trace_id, http_status=error.status)
    else:
        answer = outcome.result_body or ""
        prediction = score(answer, case)
        record.update(
            answer=answer,
            prediction=prediction,
            correct=prediction == case.gold,
            run_id=outcome.run_id,
            trace_id=outcome.trace_id,
            cache_hits=outcome.cache_hits,
            usage=outcome.root_usage.to_dict() if outcome.root_usage is not None else None,
        )
    record["seconds"] = time.monotonic() - started
    return record


def save_result(path: Path, record: dict[str, Any]) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(record) + "\n")
    temporary.replace(path)


def billable_cost(record: dict[str, Any]) -> Decimal:
    usage = record.get("usage") or {}
    amount = usage.get("cost_usd")
    if amount is None:
        msg = f"Missing cost for {record['id']}"
        raise ValueError(msg)
    return Decimal(str(amount))


def check_execution(record: dict[str, Any]) -> None:
    if (
        record.get("error")
        or not record["https_fetch_observed"]
        or len(record["provider_spans"]) != EXPECTED_PROVIDER_SPANS
        or record["cache_hits"] != 0
    ):
        msg = f"Failed case {record['id']}: {record.get('error', 'unexpected execution evidence')}"
        raise ValueError(msg)


@dataclass(frozen=True)
class Run:
    transport: CaseTransport
    server: PayloadServer
    base_url: str
    prefix: str
    output: Path
    budget: Decimal

    def call(self, case: Case, settings: Settings) -> dict[str, Any]:
        path = payload_path(case, self.prefix)
        self.server.payloads[path] = case.payload
        self.server.delivered.discard(path)
        try:
            result = evaluate(self.transport, case, self.base_url + path, settings)
            result["https_fetch_observed"] = path in self.server.delivered
            return result
        finally:
            del self.server.payloads[path]
            self.server.delivered.discard(path)

    def probe(self, case: Case, settings: Settings) -> Decimal:
        path = payload_path(case, self.prefix)
        self.server.payloads[path] = case.payload
        response = httpx.get(self.base_url + path, timeout=20)
        if response.status_code != HTTPStatus.OK or response.content != case.payload:
            msg = f"HTTPS test could not retrieve the expected JSON (HTTP {response.status_code})"
            raise ValueError(msg)
        result = self.call(case, settings)
        save_result(self.output / "probe.json", result)
        check_execution(result)
        if result.get("prediction") is None:
            msg = "HTTPS probe did not produce a fresh valid option"
            raise ValueError(msg)
        cost = billable_cost(result)
        LOGGER.info(
            "Probe passed for %s. HTTPS download observed, answer %s, $%s.", case.identifier, result["prediction"], cost
        )
        return cost

    def arm(self, edge: int, cases: list[Case], settings: Settings, spent: Decimal) -> Decimal:
        directory = self.output / str(edge)
        directory.mkdir(exist_ok=True)
        pending, previous = resume_arm(directory, cases, settings)
        spent += sum((billable_cost(result) for result in previous), Decimal(0))
        started = time.monotonic()
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            for start in range(0, len(pending), WORKERS):
                if spent >= self.budget:
                    msg = f"Stopped after ${spent} in recorded model charges"
                    raise ValueError(msg)
                batch = pending[start : start + WORKERS]
                records = list(pool.map(lambda case: self.call(case, settings), batch))
                spent += save_batch(directory, records)
                done = len(previous) + start + len(batch)
                if start % 20 == 0 or done == len(cases):
                    LOGGER.info("%d px: %d/%d. Total model charges $%s.", edge, done, len(cases), spent)
        save_result(
            self.output / f"{edge}-timing.json", {"seconds": time.monotonic() - started, "resumed": len(previous)}
        )
        return spent


def resume_arm(directory: Path, cases: list[Case], settings: Settings) -> tuple[list[Case], list[dict[str, Any]]]:
    pending = []
    previous = []
    for case in cases:
        path = directory / f"{case.identifier}.json"
        if not path.exists():
            pending.append(case)
            continue
        result = json.loads(path.read_text())
        check_saved_case(result, case, settings)
        if result.get("error") in {"engine_at_capacity", "engine_not_admitted"} and not result["provider_spans"]:
            pending.append(case)
            continue
        check_execution(result)
        previous.append(result)
    return pending, previous


def check_saved_case(result: dict[str, Any], case: Case, settings: Settings) -> None:
    expected = (case.identifier, case.gold, hashlib.sha256(case.payload).hexdigest(), asdict(settings))
    observed = (result["id"], result["gold"], result["payload_sha256"], result.get("settings"))
    if observed != expected:
        msg = f"Saved result does not match {case.identifier}"
        raise ValueError(msg)


def save_batch(directory: Path, records: list[dict[str, Any]]) -> Decimal:
    for result in records:
        save_result(directory / f"{result['id']}.json", result)
    for result in records:
        check_execution(result)
    return sum((billable_cost(result) for result in records), Decimal(0))


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate pinned MMMU dev images through hosted ScreamingFace.")
    parser.add_argument("--shards", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--public-url", default=os.environ.get("VLM_TTA_HTTPS_ORIGIN"))
    parser.add_argument("--budget-usd", type=Decimal, default=Decimal(2))
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--probe-only", action="store_true")
    args = parser.parse_args()
    if not args.public_url or not re.fullmatch(r"https://[a-zA-Z0-9.-]+/?", args.public_url):
        parser.error("--public-url must be the HTTPS origin forwarding to the local port")
    if not args.budget_usd.is_finite() or args.budget_usd <= 0:
        parser.error("--budget-usd must be positive and finite")
    return args


def execute(run: Run, arms: dict[int, list[Case]], settings: dict[int, Settings], *, probe_only: bool) -> None:
    probe = next(case for case in arms[1024] if case.identifier == PROBE)
    probe_path = run.output / "probe.json"
    if probe_path.is_file():
        result = json.loads(probe_path.read_text())
        check_saved_case(result, probe, settings[1024])
        check_execution(result)
        if result.get("prediction") is None:
            msg = "The saved probe did not produce a valid option"
            raise ValueError(msg)
        spent = billable_cost(result)
    else:
        spent = run.probe(probe, settings[1024])
    if not probe_only:
        for edge in ARMS:
            spent = run.arm(edge, arms[edge], settings[edge], spent)


def main() -> None:
    args = arguments()
    if sf.__version__ != SDK_VERSION:
        msg = f"Run with the recorded SDK: uv run --with screamingface=={SDK_VERSION}"
        raise SystemExit(msg)
    if args.download:
        download_shards(args.shards)
    arms = read_cases(args.shards)
    experiments = Path(__file__).resolve().parents[1] / "experiments"
    settings = {
        edge: read_settings(experiments / f"mmmu-dev-gemini-flash-{edge}px-2026-11-13.toml", edge) for edge in ARMS
    }
    args.output.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    tokens = _AccessTokenStore()
    _seed_access_tokens(tokens, os.environ, monotonic_now=time.monotonic(), wall_now=time.time())
    auth = _default_caller_auth(ENGINE, token_store=tokens)
    transport = cast("CaseTransport", Url4CloudTransport(ENGINE, auth))
    try:
        with serve(args.port) as server:
            LOGGER.info("Waiting for ScreamingFace sign-in in the browser.")
            with contextlib.redirect_stdout(io.StringIO()):
                auth.login(timeout=300)
            run = Run(
                transport, server, args.public_url.rstrip("/"), secrets.token_hex(16), args.output, args.budget_usd
            )
            execute(run, arms, settings, probe_only=args.probe_only)
    finally:
        transport.close()
        auth.close()


if __name__ == "__main__":
    main()
