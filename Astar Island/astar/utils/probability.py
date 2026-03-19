from __future__ import annotations

from math import log
from typing import Iterable, Sequence


def clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def normalize_distribution(
    values: Sequence[float], floor: float = 0.01
) -> list[float]:
    if not values:
        raise ValueError("Cannot normalize an empty distribution.")
    if floor < 0.0:
        raise ValueError("Probability floor must be non-negative.")
    if floor * len(values) >= 1.0:
        raise ValueError(
            "Probability floor is too large for the distribution size."
        )

    safe_values = [max(float(value), 0.0) for value in values]
    total = sum(safe_values)
    if total <= 0.0:
        base_distribution = [1.0 / len(safe_values) for _ in safe_values]
    else:
        base_distribution = [value / total for value in safe_values]

    reserved_mass = floor * len(base_distribution)
    free_mass = 1.0 - reserved_mass
    return [floor + (value * free_mass) for value in base_distribution]


def normalize_tensor(
    tensor: list[list[list[float]]], floor: float = 0.01
) -> list[list[list[float]]]:
    return [
        [normalize_distribution(cell, floor=floor) for cell in row]
        for row in tensor
    ]


def blend_distributions(
    distributions: Iterable[Sequence[float]],
    weights: Sequence[float],
    floor: float = 0.01,
) -> list[float]:
    distributions = list(distributions)
    if not distributions:
        raise ValueError("At least one distribution is required.")
    if len(distributions) != len(weights):
        raise ValueError("Distribution and weight counts must match.")

    size = len(distributions[0])
    blended = [0.0 for _ in range(size)]
    for distribution, weight in zip(distributions, weights):
        for index, value in enumerate(distribution):
            blended[index] += float(value) * float(weight)
    return normalize_distribution(blended, floor=floor)


def argmax_index(values: Sequence[float]) -> int:
    return max(range(len(values)), key=lambda index: values[index])


def entropy(values: Sequence[float]) -> float:
    total = 0.0
    for value in values:
        if value > 0.0:
            total -= value * log(value)
    return total
