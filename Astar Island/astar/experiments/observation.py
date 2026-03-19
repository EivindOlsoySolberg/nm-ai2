from __future__ import annotations

from dataclasses import dataclass
import logging

from ..api.client import AstarIslandApiClient
from ..data.store import ObservationStore
from ..types import ObservationRequest, Viewport
from ..utils.grid import generate_viewports, is_coast_cell, viewport_around
from ..world import WorldState

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class ObservationTarget:
    viewport: Viewport
    reason: str
    score: float

    def to_dict(self) -> dict[str, int | float | str]:
        return {
            "x": self.viewport.x,
            "y": self.viewport.y,
            "w": self.viewport.w,
            "h": self.viewport.h,
            "reason": self.reason,
            "score": round(self.score, 3),
        }


class ViewportSelector:
    def build_plan(
        self, world_state: WorldState, max_queries: int, viewport_size: int = 15
    ) -> list[ObservationTarget]:
        raise NotImplementedError


class HeuristicViewportSelector(ViewportSelector):
    """Simple observation policy that favors settlements, coasts, and conflict zones."""

    def build_plan(
        self, world_state: WorldState, max_queries: int, viewport_size: int = 15
    ) -> list[ObservationTarget]:
        if max_queries <= 0:
            return []

        candidate_targets: list[ObservationTarget] = []
        candidate_targets.extend(
            self._build_settlement_targets(world_state, viewport_size=viewport_size)
        )
        candidate_targets.extend(
            self._build_conflict_targets(world_state, viewport_size=viewport_size)
        )
        candidate_targets.extend(
            self._build_coverage_targets(world_state, viewport_size=viewport_size)
        )

        deduplicated: dict[tuple[int, int, int, int], ObservationTarget] = {}
        for target in candidate_targets:
            key = (
                target.viewport.x,
                target.viewport.y,
                target.viewport.w,
                target.viewport.h,
            )
            current = deduplicated.get(key)
            if current is None or current.score < target.score:
                deduplicated[key] = target

        ranked = sorted(
            deduplicated.values(),
            key=lambda target: target.score,
            reverse=True,
        )
        return ranked[:max_queries]

    def _build_settlement_targets(
        self, world_state: WorldState, viewport_size: int
    ) -> list[ObservationTarget]:
        targets: list[ObservationTarget] = []
        for settlement in world_state.initial_settlements:
            x = int(settlement["x"])
            y = int(settlement["y"])
            viewport = viewport_around(
                x=x,
                y=y,
                width=world_state.width,
                height=world_state.height,
                viewport_w=min(viewport_size, world_state.width),
                viewport_h=min(viewport_size, world_state.height),
            )
            reason = "initial_settlement"
            score = self._score_viewport(world_state, viewport) + 30.0
            if bool(settlement.get("has_port", False)) or is_coast_cell(
                world_state.initial_grid, y, x
            ):
                reason = "coastal_settlement"
                score += 8.0
            targets.append(ObservationTarget(viewport=viewport, reason=reason, score=score))
        return targets

    def _build_conflict_targets(
        self, world_state: WorldState, viewport_size: int
    ) -> list[ObservationTarget]:
        targets: list[ObservationTarget] = []
        settlements = world_state.initial_settlements
        for index, left in enumerate(settlements):
            for right in settlements[index + 1 :]:
                lx = int(left["x"])
                ly = int(left["y"])
                rx = int(right["x"])
                ry = int(right["y"])
                distance = abs(lx - rx) + abs(ly - ry)
                if distance > max(10, viewport_size + 2):
                    continue
                midpoint_x = (lx + rx) // 2
                midpoint_y = (ly + ry) // 2
                viewport = viewport_around(
                    x=midpoint_x,
                    y=midpoint_y,
                    width=world_state.width,
                    height=world_state.height,
                    viewport_w=min(viewport_size, world_state.width),
                    viewport_h=min(viewport_size, world_state.height),
                )
                score = self._score_viewport(world_state, viewport) + 20.0 - distance
                targets.append(
                    ObservationTarget(
                        viewport=viewport,
                        reason="potential_conflict_zone",
                        score=score,
                    )
                )
        return targets

    def _build_coverage_targets(
        self, world_state: WorldState, viewport_size: int
    ) -> list[ObservationTarget]:
        # TODO: Replace the generic coverage scan with a learned acquisition strategy.
        candidates = generate_viewports(
            world_state.width,
            world_state.height,
            viewport_w=min(viewport_size, world_state.width),
            viewport_h=min(viewport_size, world_state.height),
            stride=max(4, viewport_size // 2),
        )
        return [
            ObservationTarget(
                viewport=viewport,
                reason="coverage_scan",
                score=self._score_viewport(world_state, viewport),
            )
            for viewport in candidates
        ]

    def _score_viewport(self, world_state: WorldState, viewport: Viewport) -> float:
        score = 0.0
        for y in range(viewport.y, viewport.y + viewport.h):
            for x in range(viewport.x, viewport.x + viewport.w):
                initial_class = world_state.initial_class(y, x)
                if initial_class in (1, 2, 3):
                    score += 5.0
                elif initial_class == 4:
                    score += 1.0
                elif initial_class == 5:
                    score -= 1.5
                elif is_coast_cell(world_state.initial_grid, y, x):
                    score += 2.0
                if world_state.observation_count(y, x) == 0:
                    score += 1.2
                score += 2.0 * world_state.uncertainty(y, x)
        return score


@dataclass(slots=True)
class ObservationEngine:
    client: AstarIslandApiClient
    store: ObservationStore
    selector: ViewportSelector

    def collect(
        self,
        round_id: str,
        world_state: WorldState,
        max_queries: int,
        viewport_size: int = 15,
    ) -> list[dict[str, int | float | str]]:
        """Collect observations and persist each API response for later replay/debugging."""

        targets = self.selector.build_plan(
            world_state,
            max_queries=max_queries,
            viewport_size=viewport_size,
        )
        for index, target in enumerate(targets):
            request = ObservationRequest(
                round_id=round_id,
                seed_index=world_state.seed_index,
                viewport=target.viewport,
            )
            observation = self.client.simulate(request)
            observation.metadata["reason"] = target.reason
            observation.metadata["score"] = round(target.score, 3)
            observation.metadata["query_index"] = index
            world_state.apply_observation(observation)
            self.store.save_observation(round_id, world_state.seed_index, observation)
            logger.info(
                "Seed %s observed viewport (%s,%s,%s,%s) reason=%s score=%.2f query=%s/%s",
                world_state.seed_index,
                target.viewport.x,
                target.viewport.y,
                target.viewport.w,
                target.viewport.h,
                target.reason,
                target.score,
                observation.queries_used,
                observation.queries_max,
            )
        return [target.to_dict() for target in targets]
