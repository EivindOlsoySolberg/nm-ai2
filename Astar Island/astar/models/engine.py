from __future__ import annotations

from dataclasses import dataclass

from ..features.extractor import FeatureExtractor
from ..types import ProbabilityGrid
from ..utils.probability import normalize_tensor
from ..world import WorldState
from .base import PredictionModel


@dataclass(slots=True)
class PredictionEngine:
    model: PredictionModel
    feature_extractor: FeatureExtractor
    floor: float = 0.01

    def generate(self, world_state: WorldState) -> ProbabilityGrid:
        features = self.feature_extractor.extract(world_state)
        prediction = self.model.predict(world_state, features)
        return normalize_tensor(prediction, floor=self.floor)
