"""Read the pinned V* Bench questions, images and target boxes.

Files are the Hugging Face repository's own, cached locally by revision. `test_questions.jsonl` lists
the questions; each image has an annotation file with the boxes of its target objects as
`[x, y, width, height]` in source pixels.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx

DATASET = "craigwu/vstar_bench"
FILE_URL = "https://huggingface.co/datasets/{dataset}/resolve/{revision}/{name}"
DEFAULT_CACHE = Path.home() / ".cache" / "vlm-tta" / "vstar"


def fetch(revision: str, name: str, cache: Path) -> bytes:
    path = cache / revision / name
    if not path.exists():
        url = FILE_URL.format(dataset=DATASET, revision=revision, name=name)
        content = httpx.get(url, follow_redirects=True, timeout=600).raise_for_status().content
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".part")
        partial.write_bytes(content)
        partial.replace(path)
    return path.read_bytes()


def corners(box: list[int]) -> tuple[int, int, int, int]:
    """The left, top, right and bottom of an `[x, y, width, height]` box."""
    x, y, width, height = box
    return x, y, x + width, y + height


def vstar_rows(revision: str, cache: Path = DEFAULT_CACHE) -> list[dict[str, Any]]:
    """One row per question: its ID, correct letter, prompt, image bytes and target boxes."""
    rows = []
    for line in fetch(revision, "test_questions.jsonl", cache).decode().splitlines():
        record = json.loads(line)
        annotation = json.loads(fetch(revision, str(Path(record["image"]).with_suffix(".json")), cache))
        rows.append(
            {
                "id": f"vstar_{record['question_id']}",
                "answer": record["label"],
                "text": record["text"],
                "image": fetch(revision, record["image"], cache),
                "targets": tuple(corners(box) for box in annotation["bbox"]),
            }
        )
    return rows
