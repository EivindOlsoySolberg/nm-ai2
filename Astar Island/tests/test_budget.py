from astar.experiments.runner import ExperimentRunner
from astar.features.extractor import FeatureExtractor
from astar.data.store import ObservationStore
from astar.experiments.observation import HeuristicViewportSelector


def test_budget_allocation_stays_within_cap(tmp_path) -> None:
    runner = ExperimentRunner(
        store=ObservationStore(tmp_path),
        feature_extractor=FeatureExtractor(),
        selector=HeuristicViewportSelector(),
        client=None,
    )

    budgets = runner._allocate_seed_budgets(
        seed_count=5,
        total_available=7,
        target_per_seed=3,
    )

    assert sum(budgets) == 7
    assert max(budgets) <= 3
    assert len(budgets) == 5
