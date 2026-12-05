from __future__ import annotations

import base64
import io
import tomllib
from pathlib import Path
from typing import Any

import pytest
from PIL import Image
from scripts.run_chat_probe import (
    MMMU_PROMPT,
    Call,
    calls_from_config,
    case_subject,
    chat_messages,
    check_digests,
    make_views,
    mmmu_prompt,
)

EXPERIMENTS = Path(__file__).resolve().parents[1] / "experiments"
IMAGES = {
    "max_edge": 1024,
    "jpeg_quality": 65,
    "jpeg_optimize": True,
    "tile_long_axis_fraction": 0.6,
    "order": ["original", "left", "right"],
}


def encoded(size: tuple[int, int]) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGBA", size, (200, 30, 30, 255)).save(buffer, format="PNG")
    return buffer.getvalue()


def sizes(views: dict[str, bytes]) -> dict[str, tuple[int, int]]:
    return {role: Image.open(io.BytesIO(view)).size for role, view in views.items()}


@pytest.mark.parametrize(
    ("case_id", "subject"),
    [("dev_Art_2", "Art"), ("validation_Art_Theory_12", "Art_Theory"), ("test_Computer_Science_7", "Computer_Science")],
)
def test_reads_subject_from_case_id(case_id: str, subject: str) -> None:
    assert case_subject(case_id) == subject


def test_tiles_landscape_image_along_its_width() -> None:
    views = make_views(encoded((1542, 748)), IMAGES)

    assert list(views) == ["original", "left", "right"]
    assert sizes(views) == {"original": (1024, 497), "left": (614, 497), "right": (614, 497)}


def test_tiles_portrait_image_along_its_height() -> None:
    views = make_views(encoded((600, 1200)), IMAGES)

    assert sizes(views) == {"original": (512, 1024), "left": (512, 614), "right": (512, 614)}


def test_encodes_views_deterministically() -> None:
    raw = encoded((800, 400))

    assert make_views(raw, IMAGES) == make_views(raw, IMAGES)


def test_rejects_views_whose_digests_differ() -> None:
    views = make_views(encoded((800, 400)), IMAGES)

    with pytest.raises(ValueError, match="differ from the configuration"):
        check_digests(views, ["0" * 64] * 3)


def test_formats_mmmu_question_with_lettered_options() -> None:
    row = {"question": "Which one?", "options": "['The left one.', 'Neither image']"}

    assert (
        mmmu_prompt("Answer with ANSWER: X.", row)
        == "Answer with ANSWER: X.\n\nWhich one?\nA) The left one.\nB) Neither image"
    )


def test_puts_images_in_order_before_the_text() -> None:
    messages = chat_messages([b"first", b"second"], "question")

    content = messages[0]["content"]
    assert messages[0]["role"] == "user"
    assert [part["type"] for part in content] == ["image_url", "image_url", "text"]
    urls = [part["image_url"]["url"] for part in content[:2]]
    assert [base64.b64decode(url.removeprefix("data:image/jpeg;base64,")) for url in urls] == [b"first", b"second"]
    assert content[2]["text"] == "question"


def test_single_call_uses_execution_model_and_all_views() -> None:
    cfg: dict[str, Any] = {
        "model": "openrouter/google/gemini-3-flash-preview",
        "images": IMAGES,
        "execution": {"params": {"web_search": False, "temperature": 0}},
    }

    assert calls_from_config(cfg) == [
        Call(
            "result",
            ("original", "left", "right"),
            MMMU_PROMPT,
            {"model": "openrouter/google/gemini-3-flash-preview", "params": {"web_search": False, "temperature": 0}},
        )
    ]


def test_call_series_keeps_each_calls_views_prompt_and_model() -> None:
    cfg: dict[str, Any] = {
        "images": IMAGES,
        "execution": {},
        "calls": [
            {"name": "text", "views": [], "prompt": "ready?", "model_url4": "(a)"},
            {"name": "one", "views": ["original"], "model_url4": "(b)"},
        ],
    }

    assert calls_from_config(cfg) == [Call("text", (), "ready?", "(a)"), Call("one", ("original",), MMMU_PROMPT, "(b)")]


def test_rejects_call_with_unknown_view() -> None:
    cfg: dict[str, Any] = {"images": IMAGES, "execution": {}, "calls": [{"name": "bad", "views": ["top"]}]}

    with pytest.raises(ValueError, match=r"unknown views \['top'\]"):
        calls_from_config(cfg)


@pytest.mark.parametrize(
    "name",
    [
        "mmmu-dev-three-image-chat-probe-2026-12-05",
        "mmmu-dev-three-image-chat-web-search-off-2026-12-05",
        "mmmu-dev-three-image-chat-url4-web-search-off-2026-12-05",
        "mmmu-dev-three-image-chat-url4-web-search-default-2026-12-05",
    ],
)
def test_recorded_single_call_configurations_send_all_three_views(name: str) -> None:
    cfg = tomllib.loads((EXPERIMENTS / f"{name}.toml").read_text())

    [call] = calls_from_config(cfg)

    assert call.views == ("original", "left", "right")
    assert call.prompt == MMMU_PROMPT


def test_isolation_series_names_each_recorded_call() -> None:
    name = "mmmu-dev-chat-web-search-off-isolation-2026-12-05"
    cfg = tomllib.loads((EXPERIMENTS / f"{name}.toml").read_text())

    calls = calls_from_config(cfg)

    recorded = {path.stem for path in (EXPERIMENTS / "results" / name).glob("*.json")}
    assert {call.name for call in calls} == recorded - {"attempt-1-no-input-binding"}
