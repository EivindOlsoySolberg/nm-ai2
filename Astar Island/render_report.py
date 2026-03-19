from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from astar.analysis.render_html import build_visual_report_html
from astar.config import LiveSettings
from astar.data.store import ObservationStore
from astar.utils.logging_utils import configure_logging


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Render an HTML + SVG report from saved Astar Island predictions."
    )
    parser.add_argument(
        "--prediction-dir",
        default=None,
        help="Path to a prediction run directory. Defaults to the latest available run.",
    )
    parser.add_argument(
        "--round-id",
        default=None,
        help="Optional round id hint when auto-selecting the latest prediction run.",
    )
    parser.add_argument(
        "--output-name",
        default="visual_report",
        help="Base name for the generated HTML report.",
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
    store = ObservationStore(settings.output_root)

    prediction_dir = _resolve_prediction_dir(
        store=store,
        prediction_dir=args.prediction_dir,
        round_id=args.round_id,
    )
    prediction_files = store.list_prediction_files(prediction_dir)
    if not prediction_files:
        raise RuntimeError(f"No prediction files found in {prediction_dir}")

    seed_sections = []
    round_id = ""
    for prediction_file in prediction_files:
        payload = store.load_prediction_file(prediction_file)
        round_id = str(payload["round_id"])
        observations = store.load_observations(round_id, int(payload["seed_index"]))
        seed_sections.append(
            {
                "prediction_file": str(prediction_file),
                "prediction_payload": payload,
                "observations": observations,
                "debug_json": json.dumps(payload.get("metadata", {}), indent=2),
            }
        )

    report_dir = store.create_report_dir(round_id)
    html = build_visual_report_html(
        round_id=round_id,
        prediction_dir=prediction_dir,
        seed_sections=seed_sections,
    )
    report_path = store.save_report(
        report_dir=report_dir,
        name=args.output_name,
        html=html,
        metadata={
            "round_id": round_id,
            "prediction_dir": str(prediction_dir),
            "prediction_files": [str(path) for path in prediction_files],
            "seed_count": len(seed_sections),
        },
    )
    print(f"Rendered report: {report_path}")
    return 0


def _resolve_prediction_dir(
    store: ObservationStore,
    prediction_dir: str | None,
    round_id: str | None,
) -> Path:
    if prediction_dir:
        return Path(prediction_dir).resolve()

    latest_dir = store.latest_prediction_run_dir(round_id=round_id)
    if latest_dir is None:
        raise RuntimeError("No saved prediction runs were found.")
    return latest_dir


if __name__ == "__main__":
    raise SystemExit(main())
