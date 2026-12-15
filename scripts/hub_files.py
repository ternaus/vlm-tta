"""Download files of a pinned Hugging Face dataset revision into a local cache."""

from __future__ import annotations

from typing import TYPE_CHECKING

import httpx

if TYPE_CHECKING:
    from pathlib import Path

FILE_URL = "https://huggingface.co/datasets/{dataset}/resolve/{revision}/{name}"


def fetch(dataset: str, revision: str, name: str, cache: Path) -> Path:
    """The cached file, streamed to disk on first use and moved into place only once complete."""
    path = cache / revision / name
    if not path.exists():
        url = FILE_URL.format(dataset=dataset, revision=revision, name=name)
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".part")
        with httpx.stream("GET", url, follow_redirects=True, timeout=600) as response, partial.open("wb") as stream:
            response.raise_for_status()
            for chunk in response.iter_bytes():
                stream.write(chunk)
        partial.replace(path)
    return path
