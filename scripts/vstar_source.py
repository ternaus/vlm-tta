"""Read the pinned V* Bench questions, images and target boxes.

Files are the Hugging Face repository's own, cached locally by revision. `test_questions.jsonl` lists
the questions; each image has an annotation file with the boxes of its target objects as
`[x, y, width, height]` in source pixels.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts.hub_files import fetch

DATASET = "craigwu/vstar_bench"
DEFAULT_CACHE = Path.home() / ".cache" / "vlm-tta" / "vstar"


def corners(box: list[int]) -> tuple[int, int, int, int]:
    """The left, top, right and bottom of an `[x, y, width, height]` box."""
    x, y, width, height = box
    return x, y, x + width, y + height


def vstar_rows(revision: str, cache: Path = DEFAULT_CACHE) -> list[dict[str, Any]]:
    """One row per question: its ID, correct letter, prompt, image bytes and target boxes."""

    def read(name: str) -> bytes:
        return fetch(DATASET, revision, name, cache).read_bytes()

    rows = []
    for line in read("test_questions.jsonl").decode().splitlines():
        record = json.loads(line)
        annotation = json.loads(read(str(Path(record["image"]).with_suffix(".json"))))
        rows.append(
            {
                "id": f"vstar_{record['question_id']}",
                "answer": record["label"],
                "text": record["text"],
                "image": read(record["image"]),
                "targets": tuple(corners(box) for box in annotation["bbox"]),
            }
        )
    return rows
