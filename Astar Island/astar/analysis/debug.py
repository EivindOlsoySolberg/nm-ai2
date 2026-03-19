from __future__ import annotations

from ..types import ProbabilityGrid
from ..utils.probability import argmax_index
from ..world import CLASS_NAMES, WorldState


def build_debug_report(
    world_state: WorldState, prediction: ProbabilityGrid
) -> dict[str, object]:
    uncertainty_map = world_state.uncertainty_map()
    top_uncertain = []
    for y in range(world_state.height):
        for x in range(world_state.width):
            top_uncertain.append(
                {
                    "x": x,
                    "y": y,
                    "uncertainty": round(uncertainty_map[y][x], 3),
                    "predicted_class": CLASS_NAMES[argmax_index(prediction[y][x])],
                }
            )
    top_uncertain.sort(key=lambda item: item["uncertainty"], reverse=True)

    observed_alignment = compare_prediction_to_observations(world_state, prediction)
    class_mass = summarize_class_mass(prediction)
    return {
        "seed_index": world_state.seed_index,
        "queries_used": len(world_state.query_history),
        "observed_cells": world_state.observed_cell_count(),
        "top_uncertain_cells": top_uncertain[:8],
        "observed_alignment": observed_alignment,
        "class_mass": class_mass,
    }


def compare_prediction_to_observations(
    world_state: WorldState, prediction: ProbabilityGrid
) -> dict[str, float]:
    compared = 0
    argmax_matches = 0
    inhabited_error = 0.0

    for y in range(world_state.height):
        for x in range(world_state.width):
            empirical = world_state.empirical_distribution(y, x)
            if empirical is None:
                continue
            compared += 1
            predicted_argmax = argmax_index(prediction[y][x])
            empirical_argmax = argmax_index(empirical)
            if predicted_argmax == empirical_argmax:
                argmax_matches += 1
            inhabited_error += abs(
                (prediction[y][x][1] + prediction[y][x][2])
                - (empirical[1] + empirical[2])
            )

    if compared == 0:
        return {"argmax_accuracy": 0.0, "avg_inhabited_error": 0.0}

    return {
        "argmax_accuracy": round(argmax_matches / compared, 3),
        "avg_inhabited_error": round(inhabited_error / compared, 3),
    }


def summarize_class_mass(prediction: ProbabilityGrid) -> dict[str, float]:
    totals = {name: 0.0 for name in CLASS_NAMES}
    for row in prediction:
        for cell in row:
            for index, value in enumerate(cell):
                totals[CLASS_NAMES[index]] += value
    return {key: round(value, 2) for key, value in totals.items()}


def format_debug_report(report: dict[str, object], mode: str, model_name: str) -> str:
    top_cells = report["top_uncertain_cells"]
    if not top_cells:
        cell_summary = "none"
    else:
        cell_summary = ", ".join(
            f"({cell['x']},{cell['y']})={cell['uncertainty']}"
            for cell in top_cells[:3]
        )

    alignment = report["observed_alignment"]
    return (
        f"Astar Island {mode} run using model '{model_name}'\n"
        f"Observed cells: {report['observed_cells']}\n"
        f"Queries used: {report['queries_used']}\n"
        f"Observed argmax accuracy: {alignment['argmax_accuracy']}\n"
        f"Average inhabited probability error: {alignment['avg_inhabited_error']}\n"
        f"Top uncertain cells: {cell_summary}"
    )
