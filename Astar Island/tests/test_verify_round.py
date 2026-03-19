import importlib.util
from pathlib import Path


def _load_verify_round_module():
    module_path = Path(__file__).resolve().parents[1] / "verify_round.py"
    spec = importlib.util.spec_from_file_location("astar_verify_round", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load verify_round module.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_verify_round_summary_mentions_submission_count() -> None:
    module = _load_verify_round_module()
    text = module._format_summary(
        {
            "round_id": "round-1",
            "round_detail": {
                "round_number": 1,
                "status": "active",
                "width": 40,
                "height": 40,
                "seeds_count": 5,
            },
            "team_round": {
                "seeds_submitted": 3,
                "round_score": None,
                "rank": None,
                "total_teams": None,
            },
            "budget": {"queries_used": 7, "queries_max": 50},
            "api_predictions": [],
            "local_prediction_dir": None,
            "local_prediction_count": 0,
        }
    )

    assert "Seeds submitted: 3/5" in text
    assert "Submission status: PARTIAL" in text
    assert "Diagnosis:" in text
    assert "Submitted predictions: none" in text
