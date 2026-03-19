from __future__ import annotations

from ..utils.grid import distance_map, is_coast_cell, neighbors8
from ..world import WorldState

FeatureMap = list[list[dict[str, float]]]


class FeatureExtractor:
    def extract(self, world_state: WorldState) -> FeatureMap:
        coast_targets = set()
        forest_targets = set()
        settlement_targets = set()

        for y in range(world_state.height):
            for x in range(world_state.width):
                if is_coast_cell(world_state.initial_grid, y, x):
                    coast_targets.add((y, x))
                if world_state.initial_class(y, x) == 4:
                    forest_targets.add((y, x))
                if world_state.initial_class(y, x) in (1, 2):
                    settlement_targets.add((y, x))
                if world_state.inhabited_probability(y, x) >= 0.45:
                    settlement_targets.add((y, x))

        coast_distances = distance_map(world_state.width, world_state.height, coast_targets)
        forest_distances = distance_map(world_state.width, world_state.height, forest_targets)
        max_observations = max(
            1, max(count for row in world_state.observed_totals for count in row)
        )

        feature_map: FeatureMap = []
        for y in range(world_state.height):
            row: list[dict[str, float]] = []
            for x in range(world_state.width):
                row.append(
                    {
                        "coast_score": 1.0 / (1.0 + coast_distances[y][x]),
                        "forest_score": 1.0 / (1.0 + forest_distances[y][x]),
                        "settlement_density": self._settlement_density(
                            settlement_targets, y, x
                        ),
                        "local_cluster_score": self._local_cluster_score(world_state, y, x),
                        "historical_observations": world_state.observation_count(y, x)
                        / max_observations,
                        "uncertainty": world_state.uncertainty(y, x),
                    }
                )
            feature_map.append(row)
        return feature_map

    def _settlement_density(
        self, targets: set[tuple[int, int]], y: int, x: int, radius: int = 2
    ) -> float:
        if not targets:
            return 0.0
        count = 0
        area = 0
        for ty in range(y - radius, y + radius + 1):
            for tx in range(x - radius, x + radius + 1):
                area += 1
                if (ty, tx) in targets:
                    count += 1
        return count / max(1, area)

    def _local_cluster_score(self, world_state: WorldState, y: int, x: int) -> float:
        dynamic_neighbors = 0
        for ny, nx in neighbors8(y, x, world_state.height, world_state.width):
            if world_state.initial_class(ny, nx) in (1, 2, 3, 4):
                dynamic_neighbors += 1
            elif world_state.observation_count(ny, nx) > 0 and world_state.inhabited_probability(
                ny, nx
            ) > 0.25:
                dynamic_neighbors += 1
        return dynamic_neighbors / 8.0
