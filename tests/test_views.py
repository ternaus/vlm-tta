from __future__ import annotations

import io
from dataclasses import replace
from typing import Any

import pytest
from PIL import Image
from scripts.views import (
    Question,
    as_jpeg,
    box_from_grid,
    content_box,
    fitted,
    jpeg_within,
    parse_boxes,
    view_parts,
)

CFG: dict[str, Any] = {
    "reduced_max_edge": 512,
    "crop_fraction": 0.6,
    "source_max_edge": 2000,
    "tile_max_edge": 1000,
    "detail_padding": 0.0,
    "detail_max_area": 0.8,
    "trim_tolerance": 8,
}


def png(size: tuple[int, int], ink: tuple[int, int, int, int] | None = None) -> bytes:
    """A white image, with a dark rectangle at (left, top, right, bottom) when `ink` is given."""
    image = Image.new("RGB", size, (255, 255, 255))
    if ink:
        image.paste((20, 20, 20), ink)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def size(part: bytes | str) -> tuple[int, int]:
    assert isinstance(part, bytes)
    return Image.open(io.BytesIO(part)).size


def question(images: tuple[bytes, ...], sources: tuple[bytes, ...] = ()) -> Question:
    return Question("dev_Art_1", "A", "Which?", images, sources or images, "Which?")


def test_original_view_sends_benchmark_images_unchanged() -> None:
    images = (png((800, 600)), png((300, 300)))

    assert view_parts(question(images), "original", CFG) == list(images)


def test_reduced_view_fits_each_image_within_its_edge() -> None:
    parts = view_parts(question((png((1024, 768)), png((300, 200)))), "reduced", CFG)

    assert [size(part) for part in parts] == [(512, 384), (300, 200)]


def test_center_view_adds_a_labelled_crop_per_image_after_the_originals() -> None:
    images = (png((1000, 500)), png((200, 400)))

    parts = view_parts(question(images), "center", CFG)

    assert parts[:2] == list(images)
    assert parts[2] == "Detail of <image 1>: the center, 60% of its width and height."
    assert [size(parts[3]), size(parts[5])] == [(600, 300), (120, 240)]
    assert parts[4] == "Detail of <image 2>: the center, 60% of its width and height."


@pytest.mark.parametrize(
    ("image", "sides", "tile"),
    [((1000, 500), ["left", "right"], (600, 500)), ((400, 1000), ["top", "bottom"], (400, 600))],
)
def test_tiles_view_adds_two_tiles_along_the_long_side(
    image: tuple[int, int], sides: list[str], tile: tuple[int, int]
) -> None:
    parts = view_parts(question((png(image),)), "tiles", CFG)

    assert [parts[1], parts[3]] == [f"Detail of <image 1>: the {side} 60% of its long side." for side in sides]
    assert [size(parts[2]), size(parts[4])] == [tile, tile]


def test_source_views_cut_from_the_source_and_not_the_benchmark_copy() -> None:
    benchmark, source = png((1024, 512)), png((4000, 2000))

    whole = view_parts(question((benchmark,), (source,)), "source_whole", CFG)
    tiled = view_parts(question((benchmark,), (source,)), "source_tiles", CFG)

    assert [size(part) for part in whole] == [(2000, 1000)]
    assert tiled[0] == benchmark
    assert [size(tiled[2]), size(tiled[4])] == [(1000, 833), (1000, 833)]
    assert tiled[1] == "Detail of <image 1>: the left 60% of its long side."


def test_trimmed_view_crops_empty_margins_and_labels_the_source() -> None:
    source = png((1000, 1000), ink=(300, 200, 600, 500))

    parts = view_parts(question((png((500, 500)),), (source,)), "trimmed", CFG)

    assert parts[1] == "Detail of <image 1>: its content area without empty margins."
    assert size(parts[2]) == (300, 300)


def test_trimmed_view_adds_nothing_when_the_content_fills_the_image() -> None:
    images = (png((100, 100), ink=(2, 2, 98, 98)),)

    assert view_parts(question(images), "trimmed", CFG) == list(images)


def test_localized_view_crops_the_boxes_the_model_gave() -> None:
    sources = (png((1000, 500)), png((400, 400)))

    parts = view_parts(question(sources), "localized", CFG, {2: [0, 0, 500, 250]})

    assert parts[:2] == list(sources)
    assert parts[2] == "Detail of <image 2>: the region that matters for the question."
    assert size(parts[3]) == (100, 200)
    assert len(parts) == 4


def test_localized_view_drops_a_box_that_keeps_nearly_the_whole_image() -> None:
    images = (png((1000, 500)),)

    assert view_parts(question(images), "localized", CFG, {1: [0, 0, 950, 1000]}) == list(images)


def test_rejects_unknown_view() -> None:
    with pytest.raises(ValueError, match="Unknown view"):
        view_parts(question((png((10, 10)),)), "rotated", CFG)


def test_content_box_ignores_the_corner_background_and_transparency() -> None:
    image = Image.new("RGBA", (50, 40), (0, 0, 0, 0))
    image.paste((200, 30, 30, 255), (10, 5, 30, 25))

    assert content_box(image, 8) == (10, 5, 30, 25)


def test_content_box_of_a_blank_image_is_the_whole_image() -> None:
    assert content_box(Image.new("RGB", (20, 10), (255, 255, 255)), 8) == (0, 0, 20, 10)


def test_box_from_grid_scales_ymin_xmin_ymax_xmax_to_pixels_and_clamps() -> None:
    assert box_from_grid([100, 200, 600, 1200], (1000, 500)) == (200, 50, 1000, 300)


def test_parse_boxes_reads_the_json_list_around_other_text() -> None:
    text = 'Here: [{"image": 1, "box_2d": [10, 20, 300, 400]}, {"image": 2, "box_2d": [0, 0, 5, 5]}] done'

    assert parse_boxes(text, 2) == {1: [10, 20, 300, 400], 2: [0, 0, 5, 5]}


@pytest.mark.parametrize(
    "text",
    [
        "no list",
        "[not json]",
        '[{"image": 3, "box_2d": [0, 0, 5, 5]}]',
        '[{"image": 1, "box_2d": [50, 0, 5, 5]}]',
        '[{"image": 1, "box_2d": [0, 0, 5]}]',
        '[{"image": 1, "box_2d": "all"}]',
        "[7]",
    ],
)
def test_parse_boxes_drops_entries_that_do_not_name_a_valid_box(text: str) -> None:
    assert parse_boxes(text, 2) == {}


def test_parse_boxes_reads_a_bare_object_inside_a_code_fence() -> None:
    assert parse_boxes('```json\n{"image": 1, "box_2d": [75, 118, 876, 946]}\n```', 1) == {1: [75, 118, 876, 946]}


def test_parse_boxes_merges_the_boxes_of_one_image_into_their_union() -> None:
    text = '[{"box_2d": [26, 12, 968, 469], "image": 1}, {"box_2d": [30, 529, 900, 986], "image": 1}]'

    assert parse_boxes(text, 1) == {1: [26, 12, 968, 986]}


def test_blind_view_sends_no_image() -> None:
    assert view_parts(question((png((10, 10)),)), "blind", CFG) == []


def test_grid_view_adds_four_source_tiles_after_the_original() -> None:
    parts = view_parts(question((png((100, 50)),), (png((1000, 500)),)), "grid", CFG)

    assert [size(part) for part in parts if isinstance(part, bytes)] == [(100, 50)] + [(600, 300)] * 4
    assert parts[1] == "Detail of <image 1>: the top left, 60% of its width and height."


def test_oracle_view_crops_one_box_around_all_targets() -> None:
    marked = replace(question((png((1000, 500)),)), targets=((100, 100, 150, 150), (300, 200, 400, 260)))

    parts = view_parts(marked, "oracle", CFG)

    assert size(parts[-1]) == (300, 160)


def test_oracle_view_requires_an_annotated_target() -> None:
    with pytest.raises(ValueError, match="no annotated target"):
        view_parts(question((png((100, 100)),)), "oracle", CFG)


def test_jpeg_format_re_encodes_every_png_image_and_keeps_labels() -> None:
    parts = view_parts(question((png((1000, 500)),)), "grid", CFG | {"format": "JPEG"})

    assert {Image.open(io.BytesIO(part)).format for part in parts if isinstance(part, bytes)} == {"JPEG"}
    assert len([part for part in parts if isinstance(part, str)]) == 4


def test_parse_boxes_reads_a_lone_image_numbered_from_zero() -> None:
    text = '[{"image": 0, "box_2d": [1, 2, 3, 4]}]'

    assert parse_boxes(text, 1) == {1: [1, 2, 3, 4]}
    assert parse_boxes(text, 2) == {}


@pytest.mark.parametrize(
    ("size", "source_format"), [((300, 200), "PNG"), ((300, 200), "JPEG"), ((80, 60), "PNG"), ((80, 60), "JPEG")]
)
def test_jpeg_within_matches_the_two_step_conversion(size: tuple[int, int], source_format: str) -> None:
    buffer = io.BytesIO()
    Image.effect_noise(size, 60).convert("RGB").save(buffer, format=source_format)
    raw = buffer.getvalue()

    assert jpeg_within(raw, 100) == as_jpeg(fitted(raw, 100))
