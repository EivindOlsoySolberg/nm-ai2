from __future__ import annotations

from ..features.extractor import FeatureMap
from ..types import ProbabilityGrid
from ..utils.probability import blend_distributions, normalize_distribution
from ..world import WorldState
from .base import PredictionModel


class BaselineModel(PredictionModel):
    name = "baseline"

    def predict(self, world_state: WorldState, features: FeatureMap) -> ProbabilityGrid:
        prediction: ProbabilityGrid = []
        for y in range(world_state.height):
            row = []
            for x in range(world_state.width):
                prior = self.prior_for_cell(world_state, y, x)
                empirical = world_state.empirical_distribution(y, x)
                if empirical is None:
                    row.append(prior)
                else:
                    row.append(
                        blend_distributions(
                            [prior, empirical],
                            weights=[0.35, 0.65],
                        )
                    )
            prediction.append(row)
        return prediction

    def prior_for_cell(self, world_state: WorldState, y: int, x: int) -> list[float]:
        cell_class = world_state.initial_class(y, x)
        if cell_class == 5:
            return normalize_distribution([0.01, 0.01, 0.01, 0.01, 0.01, 0.95])
        if cell_class == 4:
            return normalize_distribution([0.06, 0.04, 0.02, 0.06, 0.78, 0.04])
        if cell_class == 1:
            return normalize_distribution([0.16, 0.42, 0.16, 0.16, 0.05, 0.05])
        if cell_class == 2:
            return normalize_distribution([0.12, 0.18, 0.44, 0.14, 0.06, 0.06])
        if cell_class == 3:
            return normalize_distribution([0.18, 0.14, 0.06, 0.46, 0.10, 0.06])
        return normalize_distribution([0.88, 0.03, 0.02, 0.03, 0.02, 0.02])
