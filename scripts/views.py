"""Image views of a benchmark question for the answer bank.

Every view but `blind`, which sends no image, keeps the question's images in order. A detail view adds
crops after the images, each preceded by a text label that names its source image. Views built from the benchmark images
(`original`, `reduced`, `center`, `tiles`) can only reuse pixels the benchmark kept; `source_*`,
`trimmed`, `localized`, `grid` and `oracle` cut from the full-resolution source images. `oracle` crops
the annotated target objects, so it bounds what zooming can add and is no usable policy. The view
setting `format = "JPEG"` sends the PNG images a view builds as JPEG, for photographs.
"""

from __future__ import annotations

import io
import json
import re
from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from PIL import Image, ImageChops

if TYPE_CHECKING:
    from collections.abc import Callable

Part = bytes | str
Box = tuple[int, int, int, int]
GRID = 1000
BOX_VALUES = 4
LOCALIZED = "localized"
EDGE_KEYS = ("source_max_edge", "tile_max_edge")
JPEG_QUALITY = 95


@dataclass(frozen=True)
class Question:
    mmmu_id: str
    gold: str
    text: str
    images: tuple[bytes, ...]
    sources: tuple[bytes, ...]
    stem: str
    targets: tuple[Box, ...] = ()


def encode_png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def fitted(raw: bytes, max_edge: int) -> bytes:
    """The image within `max_edge` on its long side: source bytes if it fits, else a Lanczos PNG."""
    image = Image.open(io.BytesIO(raw))
    if max(image.size) <= max_edge:
        return raw
    image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
    return encode_png(image)


def jpeg_within(raw: bytes, max_edge: int) -> bytes:
    """`as_jpeg(fitted(raw, max_edge))` without writing the resized image as PNG in between."""
    image = Image.open(io.BytesIO(raw))
    if max(image.size) <= max_edge:
        return as_jpeg(raw)
    image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
    return encode_jpeg(image)


def as_jpeg(raw: bytes) -> bytes:
    """A PNG image re-encoded as JPEG; other formats pass unchanged."""
    image = Image.open(io.BytesIO(raw))
    return encode_jpeg(image) if image.format == "PNG" else raw


def encode_jpeg(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    flatten(image).save(buffer, format="JPEG", quality=JPEG_QUALITY)
    return buffer.getvalue()


def center_crop(raw: bytes, fraction: float) -> bytes:
    image = Image.open(io.BytesIO(raw))
    width, height = image.size
    crop_width, crop_height = round(width * fraction), round(height * fraction)
    left, top = (width - crop_width) // 2, (height - crop_height) // 2
    return encode_png(image.crop((left, top, left + crop_width, top + crop_height)))


def tiles(raw: bytes, fraction: float, max_edge: int | None = None) -> list[tuple[str, bytes]]:
    """Two tiles at either end of the long axis, each spanning `fraction` of it."""
    image = Image.open(io.BytesIO(raw))
    width, height = image.size
    if width >= height:
        tile = round(width * fraction)
        boxes = [("left", (0, 0, tile, height)), ("right", (width - tile, 0, width, height))]
    else:
        tile = round(height * fraction)
        boxes = [("top", (0, 0, width, tile)), ("bottom", (0, height - tile, width, height))]
    crops = [(side, encode_png(image.crop(box))) for side, box in boxes]
    return crops if max_edge is None else [(side, fitted(crop, max_edge)) for side, crop in crops]


def flatten(image: Image.Image) -> Image.Image:
    """The image as RGB, with transparency shown over white."""
    if "A" not in image.getbands():
        return image.convert("RGB")
    canvas = Image.new("RGBA", image.size, (255, 255, 255, 255))
    return Image.alpha_composite(canvas, image.convert("RGBA")).convert("RGB")


def content_box(image: Image.Image, tolerance: int) -> Box:
    """The smallest box holding every pixel that differs from the corner background color."""
    rgb = flatten(image)
    width, height = rgb.size
    corners = [rgb.getpixel(corner) for corner in [(0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1)]]
    background = Counter(corners).most_common(1)[0][0]
    difference = ImageChops.difference(rgb, Image.new("RGB", rgb.size, background)).convert("L")
    return difference.point(lambda value: 255 if value > tolerance else 0).getbbox() or (0, 0, width, height)


def padded(box: Box, size: tuple[int, int], fraction: float) -> Box:
    pad = round(fraction * max(size))
    left, top, right, bottom = box
    return max(left - pad, 0), max(top - pad, 0), min(right + pad, size[0]), min(bottom + pad, size[1])


def area(box: Box) -> int:
    return (box[2] - box[0]) * (box[3] - box[1])


def detail(raw: bytes, box: Box, cfg: dict[str, Any]) -> bytes | None:
    """The crop at `box`, fitted to the tile edge, or None when it keeps nearly the whole image."""
    image = Image.open(io.BytesIO(raw))
    box = padded(box, image.size, cfg["detail_padding"])
    if area(box) >= cfg["detail_max_area"] * image.size[0] * image.size[1]:
        return None
    return fitted(encode_png(image.crop(box)), cfg["tile_max_edge"])


def trimmed_detail(raw: bytes, cfg: dict[str, Any]) -> bytes | None:
    """The content area of a source image without its empty margins, if that removes enough."""
    image = Image.open(io.BytesIO(raw))
    return detail(raw, content_box(image, cfg["trim_tolerance"]), cfg)


def box_from_grid(box: list[float], size: tuple[int, int]) -> Box:
    """Pixel box from a model's `[ymin, xmin, ymax, xmax]` on the 0-1000 grid."""
    ymin, xmin, ymax, xmax = (min(max(round(value), 0), GRID) for value in box)
    width, height = size
    return xmin * width // GRID, ymin * height // GRID, xmax * width // GRID, ymax * height // GRID


def entry_box(entry: object, count: int) -> tuple[int, list[float]] | None:
    """The image number and box of a well-formed entry, else None."""
    if not isinstance(entry, dict):
        return None
    number, box = entry.get("image"), entry.get("box_2d")
    if count == 1 and number == 0:
        number = 1  # Gemini sometimes counts a lone image from zero.
    if not (isinstance(number, int) and 1 <= number <= count and isinstance(box, list) and len(box) == BOX_VALUES):
        return None
    if not all(isinstance(value, int | float) for value in box) or box[0] >= box[2] or box[1] >= box[3]:
        return None
    return number, box


def json_entries(text: str) -> list[object]:
    """The JSON list or object in a reply, which may sit inside prose or a code fence."""
    match = re.search(r"[\[{].*[\]}]", text, flags=re.DOTALL)
    try:
        data = json.loads(match.group(0)) if match else []
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else [data]


def union(first: list[float], second: list[float]) -> list[float]:
    return [min(first[0], second[0]), min(first[1], second[1]), max(first[2], second[2]), max(first[3], second[3])]


def parse_boxes(text: str, count: int) -> dict[int, list[float]]:
    """One box per image from a reply of `{"image": n, "box_2d": [...]}` entries; boxes of one image merge."""
    boxes: dict[int, list[float]] = {}
    for found in filter(None, (entry_box(entry, count) for entry in json_entries(text))):
        number, box = found
        boxes[number] = box if number not in boxes else union(boxes[number], box)
    return boxes


def labelled(question: Question, label: str, crops: dict[int, bytes | None]) -> list[Part]:
    """The question's images followed by each available crop, labelled by its source image."""
    parts: list[Part] = list(question.images)
    for number in sorted(crops):
        if (crop := crops[number]) is not None:
            parts += [f"Detail of <image {number}>: {label}.", crop]
    return parts


def center_parts(question: Question, fraction: float) -> list[Part]:
    parts: list[Part] = list(question.images)
    for number, image in enumerate(question.images, start=1):
        label = f"Detail of <image {number}>: the center, {fraction:.0%} of its width and height."
        parts += [label, center_crop(image, fraction)]
    return parts


def tile_parts(question: Question, fraction: float, max_edge: int | None) -> list[Part]:
    """Tiles of the benchmark images, or of the sources fitted to `max_edge`."""
    parts: list[Part] = list(question.images)
    cut_from = question.images if max_edge is None else question.sources
    for number, raw in enumerate(cut_from, start=1):
        for side, crop in tiles(raw, fraction, max_edge):
            parts += [f"Detail of <image {number}>: the {side} {fraction:.0%} of its long side.", crop]
    return parts


def localized_parts(question: Question, boxes: dict[int, list[float]], cfg: dict[str, Any]) -> list[Part]:
    crops: dict[int, bytes | None] = {}
    for number, source in enumerate(question.sources, start=1):
        if number in boxes:
            region = box_from_grid(boxes[number], Image.open(io.BytesIO(source)).size)
            crops[number] = detail(source, region, cfg)
    return labelled(question, "the region that matters for the question", crops)


def grid_parts(question: Question, fraction: float, max_edge: int) -> list[Part]:
    """Four overlapping source tiles per image, each spanning `fraction` of its width and height."""
    parts: list[Part] = list(question.images)
    for number, source in enumerate(question.sources, start=1):
        image = Image.open(io.BytesIO(source))
        width, height = image.size
        tile_width, tile_height = round(width * fraction), round(height * fraction)
        for row, top in (("top", 0), ("bottom", height - tile_height)):
            for column, left in (("left", 0), ("right", width - tile_width)):
                crop = image.crop((left, top, left + tile_width, top + tile_height))
                label = f"the {row} {column}, {fraction:.0%} of its width and height"
                parts += [f"Detail of <image {number}>: {label}.", fitted(encode_png(crop), max_edge)]
    return parts


def oracle_parts(question: Question, cfg: dict[str, Any]) -> list[Part]:
    """One crop around all annotated targets of a one-image question, keeping their relative position."""
    if not question.targets:
        msg = f"{question.mmmu_id} has no annotated target"
        raise ValueError(msg)
    lefts, tops, rights, bottoms = zip(*question.targets, strict=True)
    box = min(lefts), min(tops), max(rights), max(bottoms)
    return labelled(question, "the region that matters for the question", {1: detail(question.sources[0], box, cfg)})


def view_parts(
    question: Question, view: str, cfg: dict[str, Any], boxes: dict[int, list[float]] | None = None
) -> list[Part]:
    """The parts of one view; `boxes` are the model's regions, needed only by `localized`."""
    builders: dict[str, Callable[[], list[Part]]] = {
        "original": lambda: list(question.images),
        "blind": list,
        "reduced": lambda: [fitted(image, cfg["reduced_max_edge"]) for image in question.images],
        "source_whole": lambda: [fitted(source, cfg["source_max_edge"]) for source in question.sources],
        "center": lambda: center_parts(question, cfg["crop_fraction"]),
        "tiles": lambda: tile_parts(question, cfg["crop_fraction"], None),
        "source_tiles": lambda: tile_parts(question, cfg["crop_fraction"], cfg["tile_max_edge"]),
        "trimmed": lambda: labelled(
            question,
            "its content area without empty margins",
            {n: trimmed_detail(source, cfg) for n, source in enumerate(question.sources, start=1)},
        ),
        LOCALIZED: lambda: localized_parts(question, boxes or {}, cfg),
        "grid": lambda: grid_parts(question, cfg["crop_fraction"], cfg["tile_max_edge"]),
        "oracle": lambda: oracle_parts(question, cfg),
    }
    if view not in builders:
        msg = f"Unknown view {view!r}"
        raise ValueError(msg)
    parts = builders[view]()
    if cfg.get("format") != "JPEG":
        return parts
    return [part if isinstance(part, str) else as_jpeg(part) for part in parts]


def scaled_edges(cfg: dict[str, Any], scale: float) -> dict[str, Any]:
    """The view settings with the source and tile edges multiplied by `scale`."""
    return {name: round(value * scale) if name in EDGE_KEYS else value for name, value in cfg.items()}
