from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

ProbabilityVector = list[float]
ProbabilityGrid = list[list[ProbabilityVector]]


@dataclass(slots=True)
class Viewport:
    x: int
    y: int
    w: int
    h: int

    def to_payload(self) -> dict[str, int]:
        return {"x": self.x, "y": self.y, "w": self.w, "h": self.h}


@dataclass(slots=True)
class SettlementSnapshot:
    x: int
    y: int
    population: float | None = None
    food: float | None = None
    wealth: float | None = None
    defense: float | None = None
    has_port: bool = False
    alive: bool = True
    owner_id: int | None = None

    @classmethod
    def from_api(cls, payload: dict[str, Any]) -> "SettlementSnapshot":
        return cls(
            x=int(payload["x"]),
            y=int(payload["y"]),
            population=_float_or_none(payload.get("population")),
            food=_float_or_none(payload.get("food")),
            wealth=_float_or_none(payload.get("wealth")),
            defense=_float_or_none(payload.get("defense")),
            has_port=bool(payload.get("has_port", False)),
            alive=bool(payload.get("alive", True)),
            owner_id=payload.get("owner_id"),
        )


@dataclass(slots=True)
class ObservationRequest:
    round_id: str
    seed_index: int
    viewport: Viewport

    def to_payload(self) -> dict[str, Any]:
        return {
            "round_id": self.round_id,
            "seed_index": self.seed_index,
            "viewport_x": self.viewport.x,
            "viewport_y": self.viewport.y,
            "viewport_w": self.viewport.w,
            "viewport_h": self.viewport.h,
        }


@dataclass(slots=True)
class SimulationObservation:
    grid: list[list[int]]
    settlements: list[SettlementSnapshot]
    viewport: Viewport
    width: int
    height: int
    queries_used: int
    queries_max: int
    source: str = "api"
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_api(cls, payload: dict[str, Any], source: str = "api") -> "SimulationObservation":
        viewport = Viewport(
            x=int(payload["viewport"]["x"]),
            y=int(payload["viewport"]["y"]),
            w=int(payload["viewport"]["w"]),
            h=int(payload["viewport"]["h"]),
        )
        settlements = [
            SettlementSnapshot.from_api(item) for item in payload.get("settlements", [])
        ]
        return cls(
            grid=[[int(cell) for cell in row] for row in payload["grid"]],
            settlements=settlements,
            viewport=viewport,
            width=int(payload["width"]),
            height=int(payload["height"]),
            queries_used=int(payload.get("queries_used", 0)),
            queries_max=int(payload.get("queries_max", 50)),
            source=source,
            metadata={},
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "grid": self.grid,
            "settlements": [asdict(item) for item in self.settlements],
            "viewport": self.viewport.to_payload(),
            "width": self.width,
            "height": self.height,
            "queries_used": self.queries_used,
            "queries_max": self.queries_max,
            "source": self.source,
            "metadata": self.metadata,
        }


@dataclass(slots=True)
class RoundDetail:
    round_id: str
    round_number: int
    status: str
    map_width: int
    map_height: int
    seeds_count: int
    initial_states: list[dict[str, Any]]


def _float_or_none(value: Any) -> float | None:
    if value is None:
        return None
    return float(value)
