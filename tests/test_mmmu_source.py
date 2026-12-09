from __future__ import annotations

import io
from typing import TYPE_CHECKING

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from PIL import Image
from scripts.mmmu_source import Source, benchmark_image, benchmark_images, case_split, case_subject, prompt

if TYPE_CHECKING:
    from pathlib import Path


def png(size: tuple[int, int]) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, (10, 120, 200)).save(buffer, format="PNG")
    return buffer.getvalue()


def test_reads_subject_and_split_from_id() -> None:
    assert (case_subject("validation_Art_Theory_12"), case_split("validation_Art_Theory_12")) == (
        "Art_Theory",
        "validation",
    )


def test_formats_inspect_multiple_choice_prompt() -> None:
    row = {"question": "<image 1> Which costs?", "options": "['$6', '$7']"}

    assert prompt(row) == (
        "Answer the following multiple choice question. The entire content of your response should be of the "
        "following format: 'ANSWER: $LETTER' (without quotes) where LETTER is one of A,B.\n\n"
        "Answer with the option's letter from the given choices directly.\n<image 1> Which costs?\n\nA) $6\nB) $7"
    )


def test_a_replacement_question_keeps_the_options_verbatim() -> None:
    row = {"question": "<image 1> Which costs?", "options": "['$6', '$7']"}

    assert prompt(row, "What is the price in <image 1>?").endswith(
        "directly.\nWhat is the price in <image 1>?\n\nA) $6\nB) $7"
    )


def test_keeps_source_bytes_of_an_image_that_fits() -> None:
    raw = png((1024, 300))

    assert benchmark_image(raw) is raw


def test_shrinks_a_large_image_to_fit_the_benchmark_edge() -> None:
    shrunk = Image.open(io.BytesIO(benchmark_image(png((2048, 1536)))))

    assert (shrunk.format, shrunk.size) == ("PNG", (1024, 768))


def test_keeps_images_in_question_order_and_skips_empty_fields() -> None:
    first, second = png((10, 10)), png((20, 10))
    row = {f"image_{n}": None for n in range(1, 8)} | {"image_1": {"bytes": first}, "image_2": {"bytes": second}}

    assert benchmark_images(row) == [first, second]


def write_shard(source: Source, ids: list[str]) -> None:
    path = source.cache / source.revision / "Art" / "dev.parquet"
    path.parent.mkdir(parents=True)
    pq.write_table(pa.table({"id": ids, "answer": ["A"] * len(ids)}), path)


def test_reads_requested_rows_from_cached_shard(tmp_path: Path) -> None:
    source = Source("MMMU/MMMU", "rev", tmp_path)
    write_shard(source, ["dev_Art_1", "dev_Art_2"])

    assert list(source.rows(["dev_Art_2"])) == ["dev_Art_2"]


def test_rejects_ids_missing_from_the_revision(tmp_path: Path) -> None:
    source = Source("MMMU/MMMU", "rev", tmp_path)
    write_shard(source, ["dev_Art_1"])

    with pytest.raises(ValueError, match="dev_Art_9"):
        source.rows(["dev_Art_9"])
