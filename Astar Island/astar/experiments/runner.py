from __future__ import annotations

from dataclasses import asdict, dataclass
import logging
from pathlib import Path
from typing import Any

from ..analysis.debug import build_debug_report, format_debug_report
from ..analysis.validation import validate_prediction_tensor
from ..api.client import ApiError, AstarIslandApiClient
from ..data.store import ObservationStore
from ..features.extractor import FeatureExtractor
from ..models import BaselineModel, ProbabilisticModel, RuleBasedModel
from ..models.engine import PredictionEngine
from ..types import SimulationObservation, SettlementSnapshot, Viewport
from ..utils.grid import extract_window
from ..world import WorldState
from .observation import HeuristicViewportSelector, ObservationEngine

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class ExperimentConfig:
    model_name: str = "baseline"
    queries_per_seed: int = 2
    save_outputs: bool = False
    submit_predictions: bool = False
    round_id: str | None = None
    probability_floor: float = 0.01
    viewport_size: int = 15
    max_total_queries: int | None = None
    dry_run: bool = True


class ExperimentRunner:
    """Coordinates observation, prediction, validation, and local artifact storage."""

    def __init__(
        self,
        store: ObservationStore,
        feature_extractor: FeatureExtractor,
        selector: HeuristicViewportSelector,
        client: AstarIslandApiClient | None = None,
    ) -> None:
        self.store = store
        self.feature_extractor = feature_extractor
        self.selector = selector
        self.client = client

    @classmethod
    def from_defaults(
        cls,
        access_token: str | None = None,
        base_url: str | None = None,
        output_root: Path | None = None,
    ) -> "ExperimentRunner":
        project_root = Path(__file__).resolve().parents[2]
        store_root = output_root or (project_root / "astar" / "data")
        return cls(
            store=ObservationStore(store_root),
            feature_extractor=FeatureExtractor(),
            selector=HeuristicViewportSelector(),
            client=AstarIslandApiClient(
                access_token=access_token,
                base_url=base_url or "https://api.ainm.no/astar-island",
            ),
        )

    def run_demo(self, config: ExperimentConfig) -> dict[str, Any]:
        world_state, observations = self._build_demo_world()
        for observation in observations:
            world_state.apply_observation(observation)

        prediction = self._build_engine(
            config.model_name,
            floor=config.probability_floor,
        ).generate(world_state)
        validation = validate_prediction_tensor(
            prediction,
            expected_height=world_state.height,
            expected_width=world_state.width,
            floor=config.probability_floor,
        )
        if not validation.valid:
            raise RuntimeError(f"Demo prediction validation failed: {validation.issues}")

        report = build_debug_report(world_state, prediction)
        summary_text = format_debug_report(report, mode="demo", model_name=config.model_name)

        result = {
            "mode": "demo",
            "model_name": config.model_name,
            "summary_text": summary_text,
            "report": report,
            "prediction": prediction,
            "world_state": world_state.to_dict(),
            "validation": asdict(validation),
        }

        if config.save_outputs:
            saved_path = self.store.save_run("demo_run", result)
            result["saved_path"] = str(saved_path)
            result["summary_text"] += f"\nSaved run: {saved_path}"

        return result

    def run_live_round(self, config: ExperimentConfig) -> dict[str, Any]:
        """Execute the end-to-end live pipeline and return a structured run summary."""

        if self.client is None:
            raise RuntimeError("Live mode requires an API client.")

        active_round = None
        round_id = config.round_id
        if round_id is None:
            active_round = self.client.get_active_round()
            round_id = str(active_round["id"])
            logger.info(
                "Using active round %s (#%s).",
                round_id,
                active_round.get("round_number", "unknown"),
            )
        else:
            logger.info("Using explicit round id %s.", round_id)

        round_detail = self.client.get_round(round_id)
        if round_detail.status != "active":
            raise RuntimeError(
                f"Round {round_id} is not active (status={round_detail.status})."
            )

        budget_before = self.client.get_budget()
        remaining_queries = max(
            0, int(budget_before["queries_max"]) - int(budget_before["queries_used"])
        )
        if config.max_total_queries is not None:
            remaining_queries = min(remaining_queries, config.max_total_queries)

        seed_budgets = self._allocate_seed_budgets(
            seed_count=round_detail.seeds_count,
            total_available=remaining_queries,
            target_per_seed=config.queries_per_seed,
        )
        prediction_run_dir = self.store.create_prediction_run_dir(round_id)
        logger.info(
            "Round %s budget before run: %s/%s used. Planned per-seed queries: %s",
            round_id,
            budget_before["queries_used"],
            budget_before["queries_max"],
            seed_budgets,
        )

        observation_engine = ObservationEngine(
            client=self.client,
            store=self.store,
            selector=self.selector,
        )

        seed_results: list[dict[str, Any]] = []
        prediction_files: list[str] = []

        for seed_index, initial_state in enumerate(round_detail.initial_states):
            world_state = WorldState(
                seed_index=seed_index,
                width=round_detail.map_width,
                height=round_detail.map_height,
                initial_grid=initial_state["grid"],
                initial_settlements=list(initial_state.get("settlements", [])),
            )
            planned_queries = seed_budgets[seed_index]
            logger.info(
                "Processing seed %s/%s with %s planned queries.",
                seed_index + 1,
                round_detail.seeds_count,
                planned_queries,
            )

            query_plan: list[dict[str, Any]] = []
            if planned_queries > 0:
                try:
                    query_plan = observation_engine.collect(
                        round_id=round_id,
                        world_state=world_state,
                        max_queries=planned_queries,
                        viewport_size=config.viewport_size,
                    )
                except ApiError as exc:
                    logger.warning(
                        "Observation collection stopped for seed %s: %s",
                        seed_index,
                        exc,
                    )
            else:
                logger.info(
                    "Seed %s has no allocated query budget; generating a heuristic-only prediction.",
                    seed_index,
                )

            prediction = self._build_engine(
                config.model_name,
                floor=config.probability_floor,
            ).generate(world_state)
            validation = validate_prediction_tensor(
                prediction,
                expected_height=world_state.height,
                expected_width=world_state.width,
                floor=config.probability_floor,
            )
            if not validation.valid:
                raise RuntimeError(
                    f"Prediction validation failed for seed {seed_index}: {validation.issues}"
                )

            report = build_debug_report(world_state, prediction)
            prediction_metadata = {
                "model_name": config.model_name,
                "dry_run": config.dry_run,
                "initial_grid": initial_state["grid"],
                "initial_settlements": list(initial_state.get("settlements", [])),
                "query_plan": query_plan,
                "queries_planned": planned_queries,
                "queries_used": len(world_state.query_history),
                "validation": asdict(validation),
                "report": report,
            }
            prediction_path = self.store.save_prediction(
                run_dir=prediction_run_dir,
                round_id=round_id,
                seed_index=seed_index,
                prediction=prediction,
                metadata=prediction_metadata,
            )
            prediction_files.append(str(prediction_path))

            submit_status = "dry-run"
            if config.submit_predictions and not config.dry_run:
                submit_response = self.client.submit_prediction(
                    round_id=round_id,
                    seed_index=seed_index,
                    prediction=prediction,
                )
                submit_status = str(submit_response.get("status", "accepted"))

            seed_result = {
                "seed_index": seed_index,
                "queries_planned": planned_queries,
                "queries_used": len(world_state.query_history),
                "observed_cells": world_state.observed_cell_count(),
                "prediction_path": str(prediction_path),
                "submit_status": submit_status,
                "validation": asdict(validation),
                "debug_report": report,
                "summary_text": format_debug_report(
                    report,
                    mode=f"live seed {seed_index}",
                    model_name=config.model_name,
                ),
            }
            seed_results.append(seed_result)
            logger.info(
                "Seed %s finished. observed_cells=%s prediction=%s submit=%s",
                seed_index,
                seed_result["observed_cells"],
                prediction_path,
                submit_status,
            )

        budget_after = self.client.get_budget()
        result = {
            "mode": "live",
            "round_id": round_id,
            "round_number": round_detail.round_number,
            "model_name": config.model_name,
            "dry_run": config.dry_run,
            "prediction_directory": str(prediction_run_dir),
            "prediction_files": prediction_files,
            "budget_before": budget_before,
            "budget_after": budget_after,
            "seed_budgets": seed_budgets,
            "seed_results": seed_results,
            "summary_text": self._format_live_summary(
                round_id=round_id,
                model_name=config.model_name,
                dry_run=config.dry_run,
                budget_before=budget_before,
                budget_after=budget_after,
                seed_results=seed_results,
                prediction_run_dir=prediction_run_dir,
            ),
        }

        if config.save_outputs:
            manifest_path = self.store.save_run(
                f"live_round_{round_id}",
                result,
            )
            result["manifest_path"] = str(manifest_path)
            result["summary_text"] += f"\nRun manifest: {manifest_path}"

        return result

    def _build_engine(self, model_name: str, floor: float) -> PredictionEngine:
        model_registry = {
            "baseline": BaselineModel(),
            "rule_based": RuleBasedModel(),
            "probabilistic": ProbabilisticModel(),
        }
        if model_name not in model_registry:
            raise ValueError(f"Unknown model: {model_name}")
        return PredictionEngine(
            model=model_registry[model_name],
            feature_extractor=self.feature_extractor,
            floor=floor,
        )

    def _allocate_seed_budgets(
        self,
        seed_count: int,
        total_available: int,
        target_per_seed: int,
    ) -> list[int]:
        if seed_count <= 0:
            return []
        if total_available <= 0 or target_per_seed <= 0:
            return [0 for _ in range(seed_count)]

        budgets = [0 for _ in range(seed_count)]
        remaining = total_available
        while remaining > 0:
            progress = False
            for index in range(seed_count):
                if budgets[index] >= target_per_seed:
                    continue
                budgets[index] += 1
                remaining -= 1
                progress = True
                if remaining == 0:
                    break
            if not progress:
                break
        return budgets

    def _format_live_summary(
        self,
        round_id: str,
        model_name: str,
        dry_run: bool,
        budget_before: dict[str, Any],
        budget_after: dict[str, Any],
        seed_results: list[dict[str, Any]],
        prediction_run_dir: Path,
    ) -> str:
        lines = [
            f"Astar Island live run for round {round_id}",
            f"Model: {model_name}",
            f"Mode: {'dry-run' if dry_run else 'submit'}",
            (
                "Budget before: "
                f"{budget_before['queries_used']}/{budget_before['queries_max']} used"
            ),
            (
                "Budget after: "
                f"{budget_after['queries_used']}/{budget_after['queries_max']} used"
            ),
            f"Prediction directory: {prediction_run_dir}",
        ]
        for seed_result in seed_results:
            lines.append(
                "Seed {seed}: queries {used}/{planned}, observed_cells={cells}, submit={submit}".format(
                    seed=seed_result["seed_index"],
                    used=seed_result["queries_used"],
                    planned=seed_result["queries_planned"],
                    cells=seed_result["observed_cells"],
                    submit=seed_result["submit_status"],
                )
            )
        return "\n".join(lines)

    def _build_demo_world(self) -> tuple[WorldState, list[SimulationObservation]]:
        initial_grid = [
            [10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10],
            [10, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 10],
            [10, 11, 1, 11, 4, 4, 11, 2, 11, 11, 11, 10],
            [10, 11, 11, 11, 4, 4, 11, 11, 11, 5, 11, 10],
            [10, 11, 11, 11, 11, 11, 11, 11, 11, 5, 11, 10],
            [10, 11, 11, 11, 11, 11, 11, 11, 11, 5, 11, 10],
            [10, 11, 11, 4, 4, 11, 11, 11, 11, 11, 11, 10],
            [10, 11, 11, 4, 4, 11, 11, 11, 11, 11, 11, 10],
            [10, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 10],
            [10, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 10],
            [10, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 10],
            [10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10],
        ]
        final_grid = [
            [10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10],
            [10, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 10],
            [10, 11, 1, 1, 4, 4, 11, 2, 2, 11, 11, 10],
            [10, 11, 11, 1, 4, 4, 11, 11, 2, 5, 11, 10],
            [10, 11, 11, 11, 11, 3, 11, 11, 11, 5, 11, 10],
            [10, 11, 11, 11, 11, 11, 11, 11, 11, 5, 11, 10],
            [10, 11, 11, 4, 4, 11, 11, 11, 11, 11, 11, 10],
            [10, 11, 11, 4, 4, 11, 1, 11, 11, 11, 11, 10],
            [10, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 10],
            [10, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 10],
            [10, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 10],
            [10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10],
        ]

        world_state = WorldState(
            seed_index=0,
            width=12,
            height=12,
            initial_grid=initial_grid,
            initial_settlements=[
                {"x": 2, "y": 2, "has_port": False, "alive": True},
                {"x": 7, "y": 2, "has_port": True, "alive": True},
            ],
        )

        viewport_a = Viewport(x=1, y=1, w=6, h=6)
        viewport_b = Viewport(x=6, y=1, w=5, h=8)

        observation_a = SimulationObservation(
            grid=extract_window(final_grid, viewport_a),
            settlements=[
                SettlementSnapshot(
                    x=2,
                    y=2,
                    population=3.4,
                    food=0.9,
                    wealth=1.2,
                    defense=0.8,
                    has_port=False,
                    alive=True,
                    owner_id=1,
                ),
                SettlementSnapshot(
                    x=3,
                    y=2,
                    population=1.5,
                    food=0.4,
                    wealth=0.6,
                    defense=0.3,
                    has_port=False,
                    alive=True,
                    owner_id=1,
                ),
            ],
            viewport=viewport_a,
            width=12,
            height=12,
            queries_used=1,
            queries_max=50,
            source="demo",
        )
        observation_b = SimulationObservation(
            grid=extract_window(final_grid, viewport_b),
            settlements=[
                SettlementSnapshot(
                    x=7,
                    y=2,
                    population=4.0,
                    food=1.4,
                    wealth=1.7,
                    defense=0.9,
                    has_port=True,
                    alive=True,
                    owner_id=2,
                ),
                SettlementSnapshot(
                    x=8,
                    y=2,
                    population=2.2,
                    food=0.7,
                    wealth=0.8,
                    defense=0.4,
                    has_port=True,
                    alive=True,
                    owner_id=2,
                ),
                SettlementSnapshot(
                    x=6,
                    y=7,
                    population=1.9,
                    food=0.5,
                    wealth=0.5,
                    defense=0.3,
                    has_port=False,
                    alive=True,
                    owner_id=1,
                ),
            ],
            viewport=viewport_b,
            width=12,
            height=12,
            queries_used=2,
            queries_max=50,
            source="demo",
        )
        return world_state, [observation_a, observation_b]
