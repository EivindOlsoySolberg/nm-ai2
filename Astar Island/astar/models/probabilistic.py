from __future__ import annotations

from ..features.extractor import FeatureMap
from ..types import ProbabilityGrid
from ..utils.probability import normalize_distribution
from ..world import PREDICTION_CLASS_COUNT, WorldState
from .base import PredictionModel
from .baseline import BaselineModel


class ProbabilisticModel(PredictionModel):
    name = "probabilistic"

    def __init__(self) -> None:
        self._baseline = BaselineModel()

    def predict(self, world_state: WorldState, features: FeatureMap) -> ProbabilityGrid:
        prediction: ProbabilityGrid = []
        for y in range(world_state.height):
            row = []
            for x in range(world_state.width):
                feature = features[y][x]
                prior = self._baseline.prior_for_cell(world_state, y, x)
                alpha = [value * 4.0 for value in prior]
                cell_counts = world_state.observed_counts[y][x]
                neighbor_counts = world_state.neighbor_counts(y, x, radius=1)

                for class_index in range(PREDICTION_CLASS_COUNT):
                    alpha[class_index] += 1.5 * cell_counts[class_index]
                    alpha[class_index] += 0.15 * neighbor_counts[class_index]

                alpha[1] += 2.0 * feature["settlement_density"]
                alpha[2] += 1.6 * feature["coast_score"] * feature["settlement_density"]
                alpha[3] += 1.2 * feature["local_cluster_score"] * feature["uncertainty"]
                alpha[4] += 1.0 * feature["forest_score"] * (1.0 - feature["settlement_density"])
                alpha[0] += 0.5 * (1.0 - feature["local_cluster_score"])

                row.append(normalize_distribution(alpha))
            prediction.append(row)
        return prediction
