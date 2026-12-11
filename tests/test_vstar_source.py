from __future__ import annotations

import io
import json
from typing import TYPE_CHECKING

from PIL import Image
from scripts.run_answer_bank import build_question
from scripts.vstar_source import vstar_rows

if TYPE_CHECKING:
    from pathlib import Path


def jpeg(size: tuple[int, int]) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, "gray").save(buffer, format="JPEG")
    return buffer.getvalue()


def cached_benchmark(cache: Path) -> None:
    folder = cache / "rev" / "direct_attributes"
    folder.mkdir(parents=True)
    record = {"image": "direct_attributes/a.jpg", "text": "Color?", "label": "B", "question_id": "7"}
    (cache / "rev" / "test_questions.jsonl").write_text(json.dumps(record) + "\n")
    (folder / "a.json").write_text(json.dumps({"bbox": [[10, 20, 30, 40]]}))
    (folder / "a.jpg").write_bytes(jpeg((3000, 1500)))


def test_rows_give_target_corners_from_the_annotated_width_and_height(tmp_path: Path) -> None:
    cached_benchmark(tmp_path)

    [row] = vstar_rows("rev", tmp_path)

    assert (row["id"], row["answer"], row["targets"]) == ("vstar_7", "B", ((10, 20, 40, 60),))


def test_question_caps_the_original_and_keeps_the_source(tmp_path: Path) -> None:
    cached_benchmark(tmp_path)

    question = build_question(vstar_rows("rev", tmp_path)[0], {"original_max_edge": 2048})

    assert Image.open(io.BytesIO(question.images[0])).size == (2048, 1024)
    assert Image.open(io.BytesIO(question.sources[0])).size == (3000, 1500)
    assert question.text == "Color?"


def test_question_stem_drops_the_answer_instruction_and_the_original_is_jpeg(tmp_path: Path) -> None:
    cached_benchmark(tmp_path)
    row = vstar_rows("rev", tmp_path)[0] | {"text": "Color?\n(A) red\nAnswer with the option's letter directly."}

    question = build_question(row, {"original_max_edge": 2048})

    assert question.stem == "Color?\n(A) red"
    assert Image.open(io.BytesIO(question.images[0])).format == "JPEG"
