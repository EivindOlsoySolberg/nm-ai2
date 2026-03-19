from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

#
# Optional local fallback for development.
# Paste your JWT token here if you do not want to use ASTAR_ACCESS_TOKEN.
# Keep this file out of commits if the token is private.
HARDCODED_ACCESS_TOKEN: str | None = None


@dataclass(slots=True)
class LiveSettings:
    """Runtime settings for the live Astar Island pipeline."""

    base_url: str = "https://api.ainm.no/astar-island"
    access_token: str | None = None
    output_root: Path | None = None
    probability_floor: float = 0.01
    preferred_queries_per_seed: int = 4
    max_total_queries: int | None = None
    viewport_size: int = 15
    save_summary: bool = True
    dry_run: bool = True

    @classmethod
    def from_env(cls, project_root: Path | None = None) -> "LiveSettings":
        root = project_root or Path(__file__).resolve().parents[1]
        output_root_env = os.getenv("ASTAR_OUTPUT_ROOT")
        output_root = Path(output_root_env) if output_root_env else root / "astar" / "data"

        max_total_queries_raw = os.getenv("ASTAR_MAX_TOTAL_QUERIES")
        max_total_queries = (
            int(max_total_queries_raw) if max_total_queries_raw else None
        )

        settings = cls(
            base_url=os.getenv("ASTAR_BASE_URL", "https://api.ainm.no/astar-island").rstrip("/"),
            access_token=os.getenv("ASTAR_ACCESS_TOKEN") or HARDCODED_ACCESS_TOKEN,
            output_root=output_root,
            probability_floor=float(os.getenv("ASTAR_PROBABILITY_FLOOR", "0.01")),
            preferred_queries_per_seed=int(
                os.getenv("ASTAR_QUERIES_PER_SEED", "4")
            ),
            max_total_queries=max_total_queries,
            viewport_size=int(os.getenv("ASTAR_VIEWPORT_SIZE", "15")),
            save_summary=_parse_bool(os.getenv("ASTAR_SAVE_SUMMARY"), default=True),
            dry_run=_parse_bool(os.getenv("ASTAR_DRY_RUN"), default=True),
        )
        settings.validate()
        return settings

    def validate(self) -> None:
        if self.output_root is None:
            raise ValueError("output_root must be configured.")
        if self.probability_floor < 0.0:
            raise ValueError("probability_floor must be non-negative.")
        if self.probability_floor * 6 >= 1.0:
            raise ValueError("probability_floor is too large for 6 classes.")
        if self.preferred_queries_per_seed < 0:
            raise ValueError("preferred_queries_per_seed must be non-negative.")
        if self.max_total_queries is not None and self.max_total_queries < 0:
            raise ValueError("max_total_queries must be non-negative.")
        if self.viewport_size < 5 or self.viewport_size > 15:
            raise ValueError("viewport_size must be between 5 and 15.")


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    return default
