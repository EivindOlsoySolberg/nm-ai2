from __future__ import annotations

from ..features.extractor import FeatureMap
from ..types import ProbabilityGrid
from ..utils.probability import blend_distributions, normalize_distribution
from ..world import WorldState
from .base import PredictionModel
from .baseline import BaselineModel


class RuleBasedModel(PredictionModel):
    name = "rule_based"

    def __init__(self) -> None:
        self._baseline = BaselineModel()

    def predict(self, world_state: WorldState, features: FeatureMap) -> ProbabilityGrid:
        prediction: ProbabilityGrid = []
        for y in range(world_state.height):
            row = []
            for x in range(world_state.width):
                base = self._baseline.prior_for_cell(world_state, y, x)
                feature = features[y][x]
                scores = list(base)

                if world_state.initial_class(y, x) != 5:
                    scores[1] += 0.9 * feature["settlement_density"]
                    scores[2] += 0.8 * feature["coast_score"] * feature["settlement_density"]
                    scores[3] += 0.6 * feature["local_cluster_score"] * feature["uncertainty"]
                    scores[4] += 0.4 * feature["forest_score"] * (1.0 - feature["settlement_density"])
                    scores[0] += 0.4 * (1.0 - feature["settlement_density"])

                empirical = world_state.empirical_distribution(y, x)
                heuristic = normalize_distribution(scores)
                if empirical is None:
                    row.append(heuristic)
                else:
                    row.append(
                        blend_distributions(
                            [heuristic, empirical],
                            weights=[0.45, 0.55],
                        )
                    )
            prediction.append(row)
        return prediction
