"""Send MMMU image views to a hosted model through the ScreamingFace SDK chat route.

A configuration names one MMMU case, how to derive its views, and either one call in
`[execution]` or a series of calls in `[[calls]]`. Each call sends the chosen views as inline
JPEG `data:` parts followed by its prompt, with response caching off and no retries. All calls
of one configuration share one sign-in. Each call's request summary and the engine's reply or
error go to `<output>/<call name>.json`.

The chat route needs SDK 0.1.19 or later. Run with `python -u` so the sign-in link appears at once.
"""

from __future__ import annotations

import argparse
import ast
import base64
import hashlib
import io
import json
import logging
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import pyarrow.parquet as pq
import screamingface as sf
from PIL import Image

LOGGER = logging.getLogger(__name__)
PARQUET_URL = "https://huggingface.co/datasets/{dataset}/resolve/{revision}/{subject}/{split}-00000-of-00001.parquet"
MMMU_PROMPT = "mmmu"


@dataclass(frozen=True)
class Call:
    name: str
    views: tuple[str, ...]
    prompt: str
    model: str | dict[str, Any]


def case_subject(case_id: str) -> str:
    """The MMMU subject of a case ID such as `dev_Art_2` or `validation_Art_Theory_12`."""
    return "_".join(case_id.split("_")[1:-1])


def fetch_case(dataset: dict[str, str]) -> dict[str, Any]:
    url = PARQUET_URL.format(
        dataset=dataset["id"],
        revision=dataset["revision"],
        subject=case_subject(dataset["case_id"]),
        split=dataset["split"],
    )
    content = httpx.get(url, follow_redirects=True, timeout=120).raise_for_status().content
    return next(row for row in pq.read_table(io.BytesIO(content)).to_pylist() if row["id"] == dataset["case_id"])


def make_views(raw: bytes, images: dict[str, Any]) -> dict[str, bytes]:
    """The resized original and two overlapping tiles anchored to the ends of the long axis."""
    image = Image.open(io.BytesIO(raw)).convert("RGB")
    image.thumbnail((images["max_edge"], images["max_edge"]), Image.Resampling.LANCZOS)
    width, height = image.size
    if width >= height:
        tile = round(width * images["tile_long_axis_fraction"])
        first, second = (0, 0, tile, height), (width - tile, 0, width, height)
    else:
        tile = round(height * images["tile_long_axis_fraction"])
        first, second = (0, 0, width, tile), (0, height - tile, width, height)
    crops = {"original": image, "left": image.crop(first), "right": image.crop(second)}
    views = {}
    for role in images["order"]:
        buffer = io.BytesIO()
        crops[role].save(buffer, format="JPEG", quality=images["jpeg_quality"], optimize=images["jpeg_optimize"])
        views[role] = buffer.getvalue()
    return views


def check_digests(views: dict[str, bytes], expected: list[str]) -> None:
    digests = [hashlib.sha256(view).hexdigest() for view in views.values()]
    if digests != expected:
        msg = f"View digests {digests} differ from the configuration {expected}"
        raise ValueError(msg)


def mmmu_prompt(instructions: str, row: dict[str, Any]) -> str:
    options = ast.literal_eval(row["options"])
    lines = [f"{chr(ord('A') + index)}) {option}" for index, option in enumerate(options)]
    return "\n".join([instructions, "", row["question"], *lines])


def default_model(cfg: dict[str, Any]) -> str | dict[str, Any]:
    execution = cfg["execution"]
    return execution.get("model_url4") or {"model": cfg["model"], "params": execution["params"]}


def calls_from_config(cfg: dict[str, Any]) -> list[Call]:
    """One call from `[execution]`, named `result`, or the `[[calls]]` series."""
    order = cfg["images"]["order"]
    calls = []
    for spec in cfg.get("calls", [{"name": "result"}]):
        views = tuple(spec.get("views", order))
        if unknown := set(views) - set(order):
            msg = f"Call {spec['name']} names unknown views {sorted(unknown)}"
            raise ValueError(msg)
        model = spec["model_url4"] if "model_url4" in spec else default_model(cfg)
        calls.append(Call(spec["name"], views, spec.get("prompt", MMMU_PROMPT), model))
    return calls


def chat_messages(views: list[bytes], text: str) -> list[dict[str, Any]]:
    parts: list[dict[str, Any]] = [
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(view).decode()}}
        for view in views
    ]
    return [{"role": "user", "content": [*parts, {"type": "text", "text": text}]}]


def build_model(model: str | dict[str, Any]) -> sf.Url4 | sf.Model:
    if isinstance(model, str):
        return sf.Url4(model)
    return sf.Model(model["model"], params=model["params"])


def run_call(client: sf.Client, call: Call, views: dict[str, bytes], text: str, timeout: float) -> dict[str, Any]:
    sent = [views[role] for role in call.views]
    messages = chat_messages(sent, text)
    model = build_model(call.model)
    record: dict[str, Any] = {
        "call": call.name,
        "sdk_version": sf.__version__,
        "model": str(model) if isinstance(call.model, str) else call.model,
        "images": [
            {"role": role, "bytes": len(view), "sha256": hashlib.sha256(view).hexdigest()}
            for role, view in zip(call.views, sent, strict=True)
        ],
        "prompt_text": text,
        "request_body_bytes": len(json.dumps({"messages": messages})),
    }
    started = time.monotonic()
    try:
        reply = client.chat.completions.create(
            model=model, messages=messages, use_cache=False, max_retries=0, timeout=timeout
        )
        record["response"] = reply.to_dict()
    except sf.ScreamingFaceError as error:
        record["error"] = {
            "type": type(error).__name__,
            "code": error.code,
            "status": error.status,
            "message": str(error),
            "trace_id": error.trace_id,
            "cause": repr(error.__cause__),
        }
    record["wall_seconds"] = round(time.monotonic() - started, 3)
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description="Send MMMU image views through the ScreamingFace chat route.")
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    cfg = tomllib.loads(args.config.read_text())
    calls = calls_from_config(cfg)
    row = fetch_case(cfg["dataset"])
    views = make_views(row["image_1"]["bytes"], cfg["images"])
    check_digests(views, cfg["images"]["expected_sha256"])
    args.output.mkdir(parents=True, exist_ok=True)

    with sf.Client(engine_url=cfg["engine"]) as client:
        client.login(timeout=900)
        for call in calls:
            text = mmmu_prompt(cfg["instructions"], row) if call.prompt == MMMU_PROMPT else call.prompt
            record = run_call(client, call, views, text, cfg["execution"]["timeout_s"])
            (args.output / f"{call.name}.json").write_text(json.dumps(record, indent=2, default=str) + "\n")
            outcome = record.get("error", {}).get("code") or record["response"]["screamingface"]["status"]
            LOGGER.info("%s: %s in %.1f s", call.name, outcome, record["wall_seconds"])


if __name__ == "__main__":
    main()
