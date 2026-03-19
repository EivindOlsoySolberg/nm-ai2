from __future__ import annotations

from ..types import Viewport


def neighbors8(y: int, x: int, height: int, width: int) -> list[tuple[int, int]]:
    points: list[tuple[int, int]] = []
    for ny in range(max(0, y - 1), min(height, y + 2)):
        for nx in range(max(0, x - 1), min(width, x + 2)):
            if ny == y and nx == x:
                continue
            points.append((ny, nx))
    return points


def extract_window(
    grid: list[list[int]], viewport: Viewport
) -> list[list[int]]:
    return [
        row[viewport.x : viewport.x + viewport.w]
        for row in grid[viewport.y : viewport.y + viewport.h]
    ]


def generate_viewports(
    width: int, height: int, viewport_w: int = 15, viewport_h: int = 15, stride: int = 8
) -> list[Viewport]:
    if viewport_w > width:
        viewport_w = width
    if viewport_h > height:
        viewport_h = height

    x_positions = _axis_positions(width, viewport_w, stride)
    y_positions = _axis_positions(height, viewport_h, stride)
    return [Viewport(x=x, y=y, w=viewport_w, h=viewport_h) for y in y_positions for x in x_positions]


def is_coast_cell(grid: list[list[int]], y: int, x: int) -> bool:
    if grid[y][x] in (10, 5):
        return False
    height = len(grid)
    width = len(grid[0]) if height else 0
    return any(grid[ny][nx] == 10 for ny, nx in neighbors8(y, x, height, width))


def distance_map(
    width: int, height: int, targets: set[tuple[int, int]]
) -> list[list[int]]:
    max_distance = width + height
    values = [[max_distance for _ in range(width)] for _ in range(height)]
    if not targets:
        return values
    for y in range(height):
        for x in range(width):
            values[y][x] = min(abs(y - ty) + abs(x - tx) for ty, tx in targets)
    return values


def _axis_positions(length: int, window: int, stride: int) -> list[int]:
    if length <= window:
        return [0]
    positions = list(range(0, length - window + 1, max(1, stride)))
    if positions[-1] != length - window:
        positions.append(length - window)
    return positions


def viewport_around(
    x: int,
    y: int,
    width: int,
    height: int,
    viewport_w: int,
    viewport_h: int,
) -> Viewport:
    viewport_w = min(viewport_w, width)
    viewport_h = min(viewport_h, height)
    left = max(0, min(x - (viewport_w // 2), width - viewport_w))
    top = max(0, min(y - (viewport_h // 2), height - viewport_h))
    return Viewport(x=left, y=top, w=viewport_w, h=viewport_h)
