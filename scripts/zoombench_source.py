"""Read the multiple-choice questions, images and key regions of a pinned ZoomBench revision.

The benchmark is one Parquet file. Its `bbox` is the key region as `[left, top, right, bottom]` in
source pixels. The open-ended counting questions and the ready-made crops are not read.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from scripts.hub_files import fetch

DATASET = "inclusionAI/ZoomBench"
DEFAULT_CACHE = Path.home() / ".cache" / "vlm-tta" / "zoombench"
COLUMNS = ["id", "query", "response", "bbox", "question_type", "image"]


def zoombench_rows(revision: str, cache: Path = DEFAULT_CACHE) -> list[dict[str, Any]]:
    """One row per multiple-choice question: its ID, correct letter, prompt, image bytes and key region."""
    # Pre-buffering holds the whole column chunks as well as the rows, which doubles the memory of a run.
    table = pq.ParquetFile(fetch(DATASET, revision, "data/test.parquet", cache), pre_buffer=False)
    return [
        {
            "id": f"zoombench_{record['id']}",
            "answer": record["response"],
            "text": record["query"],
            "image": record["image"]["bytes"],
            "targets": (tuple(round(edge) for edge in record["bbox"]),),
        }
        for batch in table.iter_batches(batch_size=32, columns=COLUMNS)
        for record in batch.to_pylist()
        if record["question_type"] == "mcq"
    ]
