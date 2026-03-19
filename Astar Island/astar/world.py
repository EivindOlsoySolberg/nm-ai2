from __future__ import annotations

from dataclasses import dataclass, field
from math import log

from .types import SimulationObservation

CLASS_NAMES = ["empty", "settlement", "port", "ruin", "forest", "mountain"]
PREDICTION_CLASS_COUNT = 6
INTERNAL_TO_CLASS = {
    10: 0,
    11: 0,
    0: 0,
    1: 1,
    2: 2,
    3: 3,
    4: 4,
    5: 5,
}


def to_prediction_class(cell_value: int) -> int:
    return INTERNAL_TO_CLASS.get(cell_value, 0)


@dataclass(slots=True)
class WorldState:
    seed_index: int
    width: int
    height: int
    initial_grid: list[list[int]]
    initial_settlements: list[dict[str, object]] = field(default_factory=list)
    query_history: list[SimulationObservation] = field(default_factory=list)
    observed_counts: list[list[list[int]]] = field(init=False)
    observed_totals: list[list[int]] = field(init=False)

    def __post_init__(self) -> None:
        self.observed_counts = [
            [[0 for _ in range(PREDICTION_CLASS_COUNT)] for _ in range(self.width)]
            for _ in range(self.height)
        ]
        self.observed_totals = [
            [0 for _ in range(self.width)] for _ in range(self.height)
        ]

    def apply_observation(self, observation: SimulationObservation) -> None:
        for local_y, row in enumerate(observation.grid):
            world_y = observation.viewport.y + local_y
            for local_x, cell in enumerate(row):
                world_x = observation.viewport.x + local_x
                cell_class = to_prediction_class(cell)
                self.observed_counts[world_y][world_x][cell_class] += 1
                self.observed_totals[world_y][world_x] += 1
        self.query_history.append(observation)

    def initial_class(self, y: int, x: int) -> int:
        return to_prediction_class(self.initial_grid[y][x])

    def observation_count(self, y: int, x: int) -> int:
        return self.observed_totals[y][x]

    def empirical_distribution(self, y: int, x: int) -> list[float] | None:
        total = self.observed_totals[y][x]
        if total == 0:
            return None
        return [count / total for count in self.observed_counts[y][x]]

    def neighbor_counts(self, y: int, x: int, radius: int = 1) -> list[float]:
        counts = [0.0 for _ in range(PREDICTION_CLASS_COUNT)]
        for ny in range(max(0, y - radius), min(self.height, y + radius + 1)):
            for nx in range(max(0, x - radius), min(self.width, x + radius + 1)):
                distance = abs(ny - y) + abs(nx - x)
                weight = 1.0 / (1.0 + distance)
                for class_index, value in enumerate(self.observed_counts[ny][nx]):
                    counts[class_index] += value * weight
        return counts

    def inhabited_probability(self, y: int, x: int) -> float:
        distribution = self.empirical_distribution(y, x)
        if distribution is not None:
            return distribution[1] + distribution[2]
        initial_class = self.initial_class(y, x)
        if initial_class in (1, 2):
            return 0.7
        if initial_class == 4:
            return 0.05
        if initial_class == 5:
            return 0.0
        return 0.15

    def uncertainty(self, y: int, x: int) -> float:
        distribution = self.empirical_distribution(y, x)
        if distribution is not None:
            return _normalized_entropy(distribution)
        initial_class = self.initial_class(y, x)
        if initial_class == 5:
            return 0.0
        if initial_class == 4:
            return 0.15
        if initial_class in (1, 2, 3):
            return 0.7
        return 0.35

    def uncertainty_map(self) -> list[list[float]]:
        return [
            [self.uncertainty(y, x) for x in range(self.width)]
            for y in range(self.height)
        ]

    def settlement_probability_map(self) -> list[list[float]]:
        return [
            [self.inhabited_probability(y, x) for x in range(self.width)]
            for y in range(self.height)
        ]

    def observed_cell_count(self) -> int:
        return sum(1 for row in self.observed_totals for value in row if value > 0)

    def to_dict(self) -> dict[str, object]:
        return {
            "seed_index": self.seed_index,
            "width": self.width,
            "height": self.height,
            "initial_grid": self.initial_grid,
            "initial_settlements": self.initial_settlements,
            "observed_counts": self.observed_counts,
            "observed_totals": self.observed_totals,
            "queries_used": len(self.query_history),
        }


def _normalized_entropy(distribution: list[float]) -> float:
    entropy = 0.0
    for value in distribution:
        if value > 0.0:
            entropy -= value * log(value)
    max_entropy = log(PREDICTION_CLASS_COUNT)
    if max_entropy == 0.0:
        return 0.0
    return entropy / max_entropy
