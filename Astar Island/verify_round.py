from __future__ import annotations

import argparse
from typing import Any, Sequence

from astar.api.client import AstarIslandApiClient
from astar.config import LiveSettings
from astar.data.store import ObservationStore
from astar.utils.logging_utils import configure_logging


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Verify Astar Island round status, submissions, and local artifacts."
    )
    parser.add_argument(
        "--round-id",
        default=None,
        help="Optional round id. If omitted, the active round is used.",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        help="Logging level, for example INFO or DEBUG.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    configure_logging(args.log_level)

    settings = LiveSettings.from_env()
    client = AstarIslandApiClient(
        access_token=settings.access_token,
        base_url=settings.base_url,
    )
    store = ObservationStore(settings.output_root)

    active_round = None
    round_id = args.round_id
    if round_id is None:
        active_round = client.get_active_round()
        round_id = str(active_round["id"])

    round_detail = client.get_round(round_id)
    my_rounds = client.my_rounds()
    round_entry = next((item for item in my_rounds if str(item["id"]) == round_id), None)
    predictions = client.my_predictions(round_id)

    budget = None
    if round_detail.status == "active":
        budget = client.get_budget()

    local_prediction_dir = store.latest_prediction_run_dir(round_id=round_id)
    local_prediction_count = 0
    if local_prediction_dir is not None:
        local_prediction_count = len(store.list_prediction_files(local_prediction_dir))
    payload = {
        "round_id": round_id,
        "round_detail": {
            "round_number": round_detail.round_number,
            "status": round_detail.status,
            "width": round_detail.map_width,
            "height": round_detail.map_height,
            "seeds_count": round_detail.seeds_count,
        },
        "team_round": round_entry,
        "budget": budget,
        "api_predictions": predictions,
        "local_prediction_dir": str(local_prediction_dir) if local_prediction_dir else None,
        "local_prediction_count": local_prediction_count,
    }

    if settings.save_summary:
        manifest_path = store.save_run(f"verify_round_{round_id}", payload)
        payload["manifest_path"] = str(manifest_path)

    print(_format_summary(payload))
    return 0


def _format_summary(payload: dict[str, Any]) -> str:
    round_detail = payload["round_detail"]
    round_entry = payload.get("team_round") or {}
    predictions = payload.get("api_predictions", [])
    budget = payload.get("budget")
    expected_seeds = int(round_detail["seeds_count"])
    submitted_seeds = int(round_entry.get("seeds_submitted", len(predictions) if predictions else 0))
    submission_status, diagnosis = _submission_diagnosis(
        submitted_seeds=submitted_seeds,
        expected_seeds=expected_seeds,
        round_status=str(round_detail["status"]),
        round_score=round_entry.get("round_score"),
        prediction_count=len(predictions),
    )
    lines = [
        f"Astar Island round verification for {payload['round_id']}",
        f"Round number: {round_detail['round_number']}",
        f"Status: {round_detail['status']}",
        f"Map: {round_detail['width']}x{round_detail['height']} with {expected_seeds} seeds",
    ]

    if budget is not None:
        lines.append(
            f"Budget: {budget['queries_used']}/{budget['queries_max']} queries used"
        )

    if round_entry:
        lines.append(
            f"Seeds submitted: {submitted_seeds}/{expected_seeds}"
        )
        lines.append(f"Submission status: {submission_status}")
        lines.append(f"Round score: {round_entry.get('round_score')}")
        lines.append(f"Rank: {round_entry.get('rank')} of {round_entry.get('total_teams')}")
    else:
        lines.append("No team-specific round entry found in /my-rounds.")
        lines.append("Submission status: UNKNOWN")

    if predictions:
        lines.append("Submitted predictions:")
        for item in sorted(predictions, key=lambda entry: entry["seed_index"]):
            lines.append(
                "  Seed {seed}: score={score} submitted_at={submitted}".format(
                    seed=item["seed_index"],
                    score=item.get("score"),
                    submitted=item.get("submitted_at"),
                )
            )
    else:
        lines.append("Submitted predictions: none reported by /my-predictions.")

    local_prediction_dir = payload.get("local_prediction_dir")
    if local_prediction_dir:
        lines.append(f"Latest local prediction directory: {local_prediction_dir}")
        lines.append(
            f"Local saved predictions in that directory: {payload.get('local_prediction_count', 0)}"
        )
    else:
        lines.append("Latest local prediction directory: none")

    lines.append(f"Diagnosis: {diagnosis}")

    if "manifest_path" in payload:
        lines.append(f"Saved verification manifest: {payload['manifest_path']}")
    return "\n".join(lines)


def _submission_diagnosis(
    *,
    submitted_seeds: int,
    expected_seeds: int,
    round_status: str,
    round_score: Any,
    prediction_count: int,
) -> tuple[str, str]:
    if submitted_seeds <= 0 and prediction_count <= 0:
        return (
            "NONE",
            "No submitted predictions were found. A 0 score is expected until at least one seed is submitted.",
        )
    if submitted_seeds < expected_seeds:
        return (
            "PARTIAL",
            "Predictions are missing for one or more seeds. Missing seeds usually force the round score down sharply and can explain a 0 score.",
        )
    if round_status in {"active", "scoring"} and round_score is None:
        return (
            "COMPLETE_PENDING_SCORE",
            "All seeds appear submitted, but scoring is not finalized yet. Wait until the round leaves active/scoring state.",
        )
    return (
        "COMPLETE",
        "All seeds appear submitted. If the score is still low, the issue is prediction quality rather than missing submissions.",
    )


if __name__ == "__main__":
    raise SystemExit(main())
