from __future__ import annotations

import asyncio
import io
import json
from dataclasses import asdict
from hashlib import sha256
from typing import TYPE_CHECKING

import httpx
import pytest
from PIL import Image
from scripts.run_mmmu_https import Settings, compile_case, payload_path, prepare_case, resume_arm, save_result, serve
from url4.io.http import HttpIOLayer
from url4.peer.server import Request, Url4Node

if TYPE_CHECKING:
    from pathlib import Path


def make_row() -> dict[str, object]:
    with io.BytesIO() as buffer:
        Image.new("RGB", (1200, 600), "red").save(buffer, format="PNG")
        picture = buffer.getvalue()
    return {
        "id": "dev_Art_1",
        "question": "Compare <image 1> and <image 2>.",
        "options": "['One', 'Two']",
        "answer": "A",
        "image_1": {"bytes": picture},
        "image_2": {"bytes": picture},
    }


def test_prepares_same_question_at_both_image_caps() -> None:
    row = make_row()
    small = prepare_case(row, 512)
    large = prepare_case(row, 1024)
    assert [image["sent_size"] for image in small.images] == [(512, 256)] * 2
    assert [image["sent_size"] for image in large.images] == [(1024, 512)] * 2
    parts = json.loads(large.payload)["messages"][0]["content"]
    assert [part["type"] for part in parts] == ["text", "image_url", "text", "image_url", "text"]
    assert parts[0]["text"] == "[image 1]"
    assert parts[2]["text"] == "[image 2]"
    assert parts[4]["text"] == "Compare [image 1] and [image 2].\n\nA) One\nB) Two"
    assert large.gold == "A"


def test_url4_fetches_envelope_as_model_context() -> None:
    case = prepare_case(make_row(), 1024)
    source = "https://example.com/case.json"
    settings = Settings("openrouter/example/model", "Use both images", 0, 1024, web_search=False)
    candidate = compile_case(case, source, settings)

    def source_response(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == source
        return httpx.Response(200, content=case.payload, headers={"Content-Type": "application/json"})

    async def evaluate() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(source_response)) as client:
            node = Url4Node(name="test", outbound=HttpIOLayer(client=client))

            @node.endpoint("/openrouter/example/model")
            async def answer(request: Request) -> str:
                assert request.context.encode() == case.payload
                assert request.intent == settings.instruction
                return "ANSWER: A"

            result = await node.evaluate(candidate.url4)
            assert result.text == "ANSWER: A"

    asyncio.run(evaluate())


def test_https_origin_only_exposes_registered_payloads() -> None:
    case = prepare_case(make_row(), 512)
    path = payload_path(case, "test")
    with serve(0) as server:
        server.payloads[path] = case.payload
        with httpx.Client(base_url=f"http://127.0.0.1:{server.server_port}") as client:
            assert client.get("/").status_code == 404
            response = client.get(path)
            assert response.content == case.payload
            assert response.headers["content-type"] == "application/json"
        assert path in server.delivered


def test_resume_checks_settings_and_retries_unadmitted_cases(tmp_path: Path) -> None:
    case = prepare_case(make_row(), 512)
    settings = Settings("openrouter/example/model", "Use both images", 0, 1024, web_search=False)
    path = tmp_path / f"{case.identifier}.json"
    record: dict[str, object] = {
        "id": case.identifier,
        "gold": case.gold,
        "payload_sha256": sha256(case.payload).hexdigest(),
        "settings": asdict(settings),
        "provider_spans": [],
        "error": "engine_at_capacity",
    }
    save_result(path, record)
    assert resume_arm(tmp_path, [case], settings) == ([case], [])
    record.pop("error")
    record.update(provider_spans=[{"provider": "openrouter"}], https_fetch_observed=True, cache_hits=0)
    save_result(path, record)
    assert resume_arm(tmp_path, [case], settings) == ([], [record])
    changed = Settings(settings.model, settings.instruction, 0, 2048, web_search=False)
    with pytest.raises(ValueError, match="does not match"):
        resume_arm(tmp_path, [case], changed)
