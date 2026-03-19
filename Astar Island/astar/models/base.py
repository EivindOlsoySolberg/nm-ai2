from __future__ import annotations

from abc import ABC, abstractmethod

from ..features.extractor import FeatureMap
from ..types import ProbabilityGrid
from ..world import WorldState


class PredictionModel(ABC):
    name = "base"

    @abstractmethod
    def predict(self, world_state: WorldState, features: FeatureMap) -> ProbabilityGrid:
        raise NotImplementedError
