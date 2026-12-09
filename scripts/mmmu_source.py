"""Read pinned MMMU rows and rebuild the hosted benchmark's prompt and images.

Shards are the per-subject Hugging Face Parquet files, cached locally by revision. The prompt is
the Inspect Evals multiple-choice template that the hosted `inspect-mmmu_multiple_choice`
benchmark sends; images go through the Inspect importer's `thumbnail((1024, 1024))` and PNG save.
Images that already fit are sent as their source bytes, as the hosted benchmark does.
"""

from __future__ import annotations

import ast
import io
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx
import pyarrow.parquet as pq
from PIL import Image

if TYPE_CHECKING:
    from collections.abc import Iterable

SHARD_URL = "https://huggingface.co/datasets/{dataset}/resolve/{revision}/{subject}/{split}-00000-of-00001.parquet"
DEFAULT_CACHE = Path.home() / ".cache" / "vlm-tta" / "mmmu"
MAX_IMAGES = 7
BENCHMARK_EDGE = 1024
PROMPT = (
    "Answer the following multiple choice question. The entire content of your response should be of the "
    "following format: 'ANSWER: $LETTER' (without quotes) where LETTER is one of {letters}.\n\n"
    "Answer with the option's letter from the given choices directly.\n{question}\n\n{options}"
)


def case_subject(mmmu_id: str) -> str:
    """The MMMU subject of an ID such as `dev_Art_2` or `validation_Art_Theory_12`."""
    return "_".join(mmmu_id.split("_")[1:-1])


def case_split(mmmu_id: str) -> str:
    return mmmu_id.split("_", 1)[0]


@dataclass(frozen=True)
class Source:
    dataset: str
    revision: str
    cache: Path = DEFAULT_CACHE

    def shard(self, subject: str, split: str) -> Path:
        path = self.cache / self.revision / subject / f"{split}.parquet"
        if not path.exists():
            url = SHARD_URL.format(dataset=self.dataset, revision=self.revision, subject=subject, split=split)
            content = httpx.get(url, follow_redirects=True, timeout=600).raise_for_status().content
            path.parent.mkdir(parents=True, exist_ok=True)
            partial = path.with_suffix(".part")
            partial.write_bytes(content)
            partial.replace(path)
        return path

    def subject_rows(self, subject: str, split: str) -> list[dict[str, Any]]:
        return pq.read_table(self.shard(subject, split)).to_pylist()

    def rows(self, mmmu_ids: Iterable[str]) -> dict[str, dict[str, Any]]:
        wanted = set(mmmu_ids)
        found = {}
        for subject, split in sorted({(case_subject(i), case_split(i)) for i in wanted}):
            for row in self.subject_rows(subject, split):
                if row["id"] in wanted:
                    found[row["id"]] = row
        if missing := wanted - found.keys():
            msg = f"{len(missing)} cases are not in {self.dataset}@{self.revision}, such as {min(missing)}"
            raise ValueError(msg)
        return found


def options(row: dict[str, Any]) -> list[str]:
    return list(ast.literal_eval(row["options"]))


def letters(row: dict[str, Any]) -> list[str]:
    return [chr(ord("A") + index) for index in range(len(options(row)))]


def lettered_options(row: dict[str, Any]) -> str:
    return "\n".join(f"{letter}) {choice}" for letter, choice in zip(letters(row), options(row), strict=True))


def stem(row: dict[str, Any]) -> str:
    """The question and its lettered options, without the answer-format instruction."""
    return f"{row['question']}\n\n{lettered_options(row)}"


def prompt(row: dict[str, Any], question: str | None = None) -> str:
    """The hosted benchmark's prompt; `question` replaces the row's question text, the options stay verbatim."""
    return PROMPT.format(
        letters=",".join(letters(row)),
        question=row["question"] if question is None else question,
        options=lettered_options(row),
    )


def benchmark_image(raw: bytes) -> bytes:
    image = Image.open(io.BytesIO(raw))
    if max(image.size) <= BENCHMARK_EDGE:
        return raw
    image.thumbnail((BENCHMARK_EDGE, BENCHMARK_EDGE))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def source_images(row: dict[str, Any]) -> list[bytes]:
    """The case's images in question order, as the dataset stores them."""
    fields = (row[f"image_{number}"] for number in range(1, MAX_IMAGES + 1))
    return [field["bytes"] for field in fields if field]


def benchmark_images(row: dict[str, Any]) -> list[bytes]:
    """The case's images in question order, as the hosted benchmark sends them."""
    return [benchmark_image(raw) for raw in source_images(row)]
