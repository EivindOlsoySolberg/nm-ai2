"""Pure Python utility functions shared across the NGD submission pipeline."""
from __future__ import annotations

from pathlib import Path


VALID_SUFFIXES = {".jpg", ".jpeg", ".png"}


def list_image_paths(input_dir: Path) -> list[Path]:
    return sorted(
        path for path in input_dir.iterdir() if path.is_file() and path.suffix.lower() in VALID_SUFFIXES
    )


def image_id_from_path(path: Path) -> int:
    return int(path.stem.split("_")[-1])


def sliding_starts(length: int, tile_size: int, overlap: float) -> list[int]:
    if length <= tile_size:
        return [0]

    stride = max(int(tile_size * (1.0 - overlap)), 1)
    starts = list(range(0, max(length - tile_size, 0) + 1, stride))
    last_start = length - tile_size
    if starts[-1] != last_start:
        starts.append(last_start)
    return sorted(set(starts))


def tile_windows(width: int, height: int, tile_size: int, overlap: float) -> list[tuple[int, int, int, int]]:
    x_starts = sliding_starts(width, tile_size, overlap)
    y_starts = sliding_starts(height, tile_size, overlap)
    return [
        (x0, y0, min(x0 + tile_size, width), min(y0 + tile_size, height))
        for y0 in y_starts
        for x0 in x_starts
    ]


def clip_box_to_image(box: list[float], width: int, height: int) -> list[float] | None:
    x1, y1, x2, y2 = box
    x1 = max(0.0, min(float(width), x1))
    y1 = max(0.0, min(float(height), y1))
    x2 = max(0.0, min(float(width), x2))
    y2 = max(0.0, min(float(height), y2))
    if x2 <= x1 or y2 <= y1:
        return None
    return [x1, y1, x2, y2]


def xyxy_to_coco(box: list[float]) -> list[float]:
    x1, y1, x2, y2 = box
    return [x1, y1, x2 - x1, y2 - y1]
