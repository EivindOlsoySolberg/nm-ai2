from __future__ import annotations

from html import escape
from typing import Any

from ..utils.probability import argmax_index

INTERNAL_TERRAIN_COLORS = {
    10: "#2f5f85",
    11: "#d9c58b",
    0: "#efe6cf",
    1: "#d97706",
    2: "#2563eb",
    3: "#7c2d12",
    4: "#2f6b3b",
    5: "#6b7280",
}
INTERNAL_TERRAIN_LABELS = {
    10: "Ocean",
    11: "Plains",
    0: "Empty",
    1: "Settlement",
    2: "Port",
    3: "Ruin",
    4: "Forest",
    5: "Mountain",
}
PREDICTION_CLASS_COLORS = {
    0: "#efe6cf",
    1: "#f59e0b",
    2: "#3b82f6",
    3: "#92400e",
    4: "#16a34a",
    5: "#4b5563",
}
PREDICTION_CLASS_LABELS = {
    0: "Empty",
    1: "Settlement",
    2: "Port",
    3: "Ruin",
    4: "Forest",
    5: "Mountain",
}


def render_seed_svg(
    prediction_payload: dict[str, Any],
    observations: list[dict[str, Any]],
) -> str:
    prediction = prediction_payload["prediction"]
    metadata = prediction_payload.get("metadata", {})
    initial_grid = metadata.get("initial_grid")
    initial_settlements = metadata.get("initial_settlements", [])
    seed_index = int(prediction_payload["seed_index"])
    height = int(prediction_payload["height"])
    width = int(prediction_payload["width"])
    cell_size = _cell_size(width, height)
    panel_gap = 48
    panel_label_height = 28
    margin = 20
    panel_width = width * cell_size
    panel_height = height * cell_size
    total_width = (panel_width * 3) + (panel_gap * 2) + (margin * 2)
    total_height = panel_height + panel_label_height + (margin * 2) + 56

    predicted_classes = [
        [argmax_index(cell) for cell in row] for row in prediction
    ]
    confidences = [[max(cell) for cell in row] for row in prediction]
    observed_mask = _observed_mask(height=height, width=width, observations=observations)
    viewport_rects = _extract_viewports(observations)

    panels = []
    if initial_grid is not None:
        panels.append(
            _render_grid_panel(
                title="Initial terrain",
                origin_x=margin,
                origin_y=margin + panel_label_height,
                width=width,
                height=height,
                cell_size=cell_size,
                cell_values=initial_grid,
                fill_for_cell=lambda y, x: INTERNAL_TERRAIN_COLORS.get(initial_grid[y][x], "#ffffff"),
                title_for_cell=lambda y, x: (
                    f"({x},{y}) "
                    f"{INTERNAL_TERRAIN_LABELS.get(initial_grid[y][x], 'Unknown')}"
                ),
                viewport_rects=viewport_rects,
                settlements=initial_settlements,
                show_observed=False,
                observed_mask=observed_mask,
            )
        )
    else:
        panels.append(
            _render_empty_panel(
                title="Initial terrain",
                origin_x=margin,
                origin_y=margin + panel_label_height,
                width_px=panel_width,
                height_px=panel_height,
                message="No initial grid metadata available.",
            )
        )

    panels.append(
        _render_grid_panel(
            title="Predicted argmax",
            origin_x=margin + panel_width + panel_gap,
            origin_y=margin + panel_label_height,
            width=width,
            height=height,
            cell_size=cell_size,
            cell_values=predicted_classes,
            fill_for_cell=lambda y, x: PREDICTION_CLASS_COLORS[predicted_classes[y][x]],
            title_for_cell=lambda y, x: _prediction_cell_title(
                x=x,
                y=y,
                prediction=prediction[y][x],
                observed=observed_mask[y][x],
            ),
            viewport_rects=viewport_rects,
            settlements=None,
            show_observed=True,
            observed_mask=observed_mask,
        )
    )
    panels.append(
        _render_grid_panel(
            title="Confidence",
            origin_x=margin + (panel_width * 2) + (panel_gap * 2),
            origin_y=margin + panel_label_height,
            width=width,
            height=height,
            cell_size=cell_size,
            cell_values=confidences,
            fill_for_cell=lambda y, x: _confidence_color(confidences[y][x]),
            title_for_cell=lambda y, x: (
                f"({x},{y}) confidence={confidences[y][x]:.3f} "
                f"observed={'yes' if observed_mask[y][x] else 'no'}"
            ),
            viewport_rects=viewport_rects,
            settlements=None,
            show_observed=True,
            observed_mask=observed_mask,
        )
    )

    legend_x = margin
    legend_y = total_height - 20
    legend = _render_legend(legend_x, legend_y)

    return (
        f"<svg class=\"seed-svg\" viewBox=\"0 0 {total_width} {total_height}\" "
        f"xmlns=\"http://www.w3.org/2000/svg\" role=\"img\" "
        f"aria-label=\"Astar Island visualization for seed {seed_index}\">"
        f"{''.join(panels)}"
        f"{legend}"
        "</svg>"
    )


def render_observation_svg(observation: dict[str, Any]) -> str:
    grid = observation["grid"]
    viewport = observation["viewport"]
    settlements = observation.get("settlements", [])
    query_index = observation.get("metadata", {}).get("query_index", 0)
    reason = observation.get("metadata", {}).get("reason", "observation")
    width = len(grid[0]) if grid else 0
    height = len(grid)
    cell_size = _cell_size(width, height)
    margin = 14
    title_height = 34
    total_width = (width * cell_size) + (margin * 2)
    total_height = (height * cell_size) + title_height + (margin * 2)

    parts = [
        f"<svg class=\"observation-svg\" viewBox=\"0 0 {total_width} {total_height}\" xmlns=\"http://www.w3.org/2000/svg\">",
        f"<text x=\"{margin}\" y=\"20\" class=\"panel-title\">Query {query_index} - {escape(str(reason))}</text>",
        (
            f"<text x=\"{margin}\" y=\"32\" class=\"panel-note\">"
            f"viewport=({viewport['x']},{viewport['y']},{viewport['w']},{viewport['h']})"
            "</text>"
        ),
        (
            f"<rect x=\"{margin - 1}\" y=\"{margin + title_height - 1}\" "
            f"width=\"{(width * cell_size) + 2}\" height=\"{(height * cell_size) + 2}\" "
            f"fill=\"#ffffff\" stroke=\"#0f172a\" stroke-width=\"1\" />"
        ),
    ]

    origin_y = margin + title_height
    for y in range(height):
        for x in range(width):
            value = int(grid[y][x])
            x_px = margin + (x * cell_size)
            y_px = origin_y + (y * cell_size)
            parts.append(
                f"<rect x=\"{x_px}\" y=\"{y_px}\" width=\"{cell_size}\" height=\"{cell_size}\" "
                f"fill=\"{INTERNAL_TERRAIN_COLORS.get(value, '#ffffff')}\" "
                f"stroke=\"#f8fafc\" stroke-width=\"0.6\">"
                f"<title>{escape(INTERNAL_TERRAIN_LABELS.get(value, 'Unknown'))} ({x},{y})</title>"
                "</rect>"
            )

    for settlement in settlements:
        local_x = int(settlement["x"]) - int(viewport["x"])
        local_y = int(settlement["y"]) - int(viewport["y"])
        if not (0 <= local_x < width and 0 <= local_y < height):
            continue
        cx = margin + (local_x * cell_size) + (cell_size / 2)
        cy = origin_y + (local_y * cell_size) + (cell_size / 2)
        fill = "#1d4ed8" if bool(settlement.get("has_port", False)) else "#d97706"
        parts.append(
            f"<circle cx=\"{cx}\" cy=\"{cy}\" r=\"{max(2.2, cell_size * 0.25)}\" "
            f"fill=\"{fill}\" stroke=\"#ffffff\" stroke-width=\"1.2\">"
            f"<title>{escape(_observation_settlement_title(settlement))}</title>"
            "</circle>"
        )

    parts.append("</svg>")
    return "".join(parts)


def _render_grid_panel(
    title: str,
    origin_x: int,
    origin_y: int,
    width: int,
    height: int,
    cell_size: int,
    cell_values: list[list[Any]],
    fill_for_cell,
    title_for_cell,
    viewport_rects: list[dict[str, int]],
    settlements: list[dict[str, Any]] | None,
    show_observed: bool,
    observed_mask: list[list[bool]],
) -> str:
    parts = [
        f"<text x=\"{origin_x}\" y=\"{origin_y - 10}\" class=\"panel-title\">{escape(title)}</text>",
        (
            f"<rect x=\"{origin_x - 1}\" y=\"{origin_y - 1}\" width=\"{(width * cell_size) + 2}\" "
            f"height=\"{(height * cell_size) + 2}\" fill=\"#ffffff\" stroke=\"#0f172a\" stroke-width=\"1\" />"
        ),
    ]

    for y in range(height):
        for x in range(width):
            x_px = origin_x + (x * cell_size)
            y_px = origin_y + (y * cell_size)
            stroke = "#111827" if show_observed and observed_mask[y][x] else "#f8fafc"
            stroke_width = "1.2" if show_observed and observed_mask[y][x] else "0.6"
            parts.append(
                f"<rect x=\"{x_px}\" y=\"{y_px}\" width=\"{cell_size}\" height=\"{cell_size}\" "
                f"fill=\"{fill_for_cell(y, x)}\" stroke=\"{stroke}\" stroke-width=\"{stroke_width}\">"
                f"<title>{escape(title_for_cell(y, x))}</title>"
                "</rect>"
            )

    for index, viewport in enumerate(viewport_rects):
        parts.append(
            f"<rect x=\"{origin_x + (viewport['x'] * cell_size)}\" "
            f"y=\"{origin_y + (viewport['y'] * cell_size)}\" "
            f"width=\"{viewport['w'] * cell_size}\" height=\"{viewport['h'] * cell_size}\" "
            f"fill=\"none\" stroke=\"{_viewport_color(index)}\" stroke-width=\"2\" stroke-dasharray=\"5 3\">"
            f"<title>{escape(_viewport_title(index, viewport))}</title>"
            "</rect>"
        )

    if settlements:
        for settlement in settlements:
            cx = origin_x + (int(settlement["x"]) * cell_size) + (cell_size / 2)
            cy = origin_y + (int(settlement["y"]) * cell_size) + (cell_size / 2)
            fill = "#1d4ed8" if bool(settlement.get("has_port", False)) else "#d97706"
            parts.append(
                f"<circle cx=\"{cx}\" cy=\"{cy}\" r=\"{max(2.5, cell_size * 0.25)}\" "
                f"fill=\"{fill}\" stroke=\"#ffffff\" stroke-width=\"1.5\">"
                f"<title>{escape(_settlement_title(settlement))}</title>"
                "</circle>"
            )
    return "".join(parts)


def _render_empty_panel(
    title: str,
    origin_x: int,
    origin_y: int,
    width_px: int,
    height_px: int,
    message: str,
) -> str:
    return (
        f"<text x=\"{origin_x}\" y=\"{origin_y - 10}\" class=\"panel-title\">{escape(title)}</text>"
        f"<rect x=\"{origin_x - 1}\" y=\"{origin_y - 1}\" width=\"{width_px + 2}\" "
        f"height=\"{height_px + 2}\" fill=\"#f8fafc\" stroke=\"#0f172a\" stroke-width=\"1\" />"
        f"<text x=\"{origin_x + 12}\" y=\"{origin_y + 24}\" class=\"panel-note\">{escape(message)}</text>"
    )


def _render_legend(origin_x: int, origin_y: int) -> str:
    entries = [
        ("Empty", PREDICTION_CLASS_COLORS[0]),
        ("Settlement", PREDICTION_CLASS_COLORS[1]),
        ("Port", PREDICTION_CLASS_COLORS[2]),
        ("Ruin", PREDICTION_CLASS_COLORS[3]),
        ("Forest", PREDICTION_CLASS_COLORS[4]),
        ("Mountain", PREDICTION_CLASS_COLORS[5]),
    ]
    parts = [f"<text x=\"{origin_x}\" y=\"{origin_y - 8}\" class=\"legend-title\">Prediction legend</text>"]
    x = origin_x
    for label, color in entries:
        parts.append(
            f"<rect x=\"{x}\" y=\"{origin_y}\" width=\"12\" height=\"12\" fill=\"{color}\" stroke=\"#0f172a\" stroke-width=\"0.6\" />"
            f"<text x=\"{x + 18}\" y=\"{origin_y + 10}\" class=\"legend-text\">{escape(label)}</text>"
        )
        x += 110
    return "".join(parts)


def _observed_mask(height: int, width: int, observations: list[dict[str, Any]]) -> list[list[bool]]:
    mask = [[False for _ in range(width)] for _ in range(height)]
    for observation in observations:
        viewport = observation["viewport"]
        for y in range(viewport["y"], viewport["y"] + viewport["h"]):
            for x in range(viewport["x"], viewport["x"] + viewport["w"]):
                if 0 <= y < height and 0 <= x < width:
                    mask[y][x] = True
    return mask


def _extract_viewports(observations: list[dict[str, Any]]) -> list[dict[str, int]]:
    return [
        {
            "x": int(observation["viewport"]["x"]),
            "y": int(observation["viewport"]["y"]),
            "w": int(observation["viewport"]["w"]),
            "h": int(observation["viewport"]["h"]),
        }
        for observation in observations
    ]


def _prediction_cell_title(
    x: int, y: int, prediction: list[float], observed: bool
) -> str:
    pairs = ", ".join(
        f"{PREDICTION_CLASS_LABELS[index]}={value:.2f}"
        for index, value in enumerate(prediction)
    )
    return f"({x},{y}) observed={'yes' if observed else 'no'} | {pairs}"


def _settlement_title(settlement: dict[str, Any]) -> str:
    return (
        f"Initial settlement ({settlement['x']},{settlement['y']}) "
        f"port={'yes' if settlement.get('has_port', False) else 'no'}"
    )


def _observation_settlement_title(settlement: dict[str, Any]) -> str:
    return (
        f"Settlement ({settlement['x']},{settlement['y']}) "
        f"port={'yes' if settlement.get('has_port', False) else 'no'} "
        f"owner={settlement.get('owner_id')} pop={settlement.get('population')}"
    )


def _viewport_title(index: int, viewport: dict[str, int]) -> str:
    return (
        f"Query {index}: x={viewport['x']} y={viewport['y']} "
        f"w={viewport['w']} h={viewport['h']}"
    )


def _viewport_color(index: int) -> str:
    colors = ["#ef4444", "#8b5cf6", "#0ea5e9", "#16a34a", "#f97316", "#ec4899"]
    return colors[index % len(colors)]


def _cell_size(width: int, height: int) -> int:
    largest_side = max(width, height)
    if largest_side <= 15:
        return 22
    if largest_side <= 25:
        return 16
    return 12


def _confidence_color(confidence: float) -> str:
    confidence = max(0.0, min(1.0, confidence))
    low = (248, 250, 252)
    high = (30, 64, 175)
    rgb = tuple(
        int(low[index] + ((high[index] - low[index]) * confidence))
        for index in range(3)
    )
    return f"rgb({rgb[0]},{rgb[1]},{rgb[2]})"
