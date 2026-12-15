from __future__ import annotations

from typing import TYPE_CHECKING

import pyarrow as pa
import pyarrow.parquet as pq
from scripts.zoombench_source import zoombench_rows

if TYPE_CHECKING:
    from pathlib import Path


def test_rows_keep_only_multiple_choice_questions_with_their_key_region(tmp_path: Path) -> None:
    (tmp_path / "rev" / "data").mkdir(parents=True)
    record = {"query": "Color?", "response": "B", "bbox": [10.4, 20.0, 30.6, 40.0], "image": {"bytes": b"png"}}
    table = pa.Table.from_pylist(
        [record | {"id": "a", "question_type": "mcq"}, record | {"id": "b", "question_type": "blank"}]
    )
    pq.write_table(table, tmp_path / "rev" / "data" / "test.parquet")

    [row] = zoombench_rows("rev", tmp_path)

    assert (row["id"], row["answer"], row["image"], row["targets"]) == ("zoombench_a", "B", b"png", ((10, 20, 31, 40),))
