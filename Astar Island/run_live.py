from __future__ import annotations

import argparse
from typing import Sequence

from astar.config import LiveSettings
from astar.experiments.runner import ExperimentConfig, ExperimentRunner
from astar.utils.logging_utils import configure_logging


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run the Astar Island live observation and prediction pipeline."
    )
    parser.add_argument(
        "--round-id",
        default=None,
        help="Optional round id. If omitted, the active round is used.",
    )
    parser.add_argument(
        "--model",
        choices=("baseline", "rule_based", "probabilistic"),
        default="rule_based",
        help="Prediction model to use.",
    )
    parser.add_argument(
        "--queries-per-seed",
        type=int,
        default=None,
        help="Preferred observation queries per seed before total budget limiting.",
    )
    parser.add_argument(
        "--max-total-queries",
        type=int,
        default=None,
        help="Optional cap on how many remaining team queries this run may consume.",
    )
    parser.add_argument(
        "--viewport-size",
        type=int,
        default=None,
        help="Viewport size to use for observations, between 5 and 15.",
    )
    parser.add_argument(
        "--floor",
        type=float,
        default=None,
        help="Probability floor applied to all six classes before submission.",
    )
    parser.add_argument(
        "--submit",
        action="store_true",
        help="Submit predictions after validation. Default behavior is dry-run only.",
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
    if args.queries_per_seed is not None:
        settings.preferred_queries_per_seed = args.queries_per_seed
    if args.max_total_queries is not None:
        settings.max_total_queries = args.max_total_queries
    if args.viewport_size is not None:
        settings.viewport_size = args.viewport_size
    if args.floor is not None:
        settings.probability_floor = args.floor
    if args.submit:
        settings.dry_run = False
    settings.validate()

    runner = ExperimentRunner.from_defaults(
        access_token=settings.access_token,
        base_url=settings.base_url,
        output_root=settings.output_root,
    )
    config = ExperimentConfig(
        model_name=args.model,
        queries_per_seed=settings.preferred_queries_per_seed,
        save_outputs=settings.save_summary,
        submit_predictions=args.submit,
        round_id=args.round_id,
        probability_floor=settings.probability_floor,
        viewport_size=settings.viewport_size,
        max_total_queries=settings.max_total_queries,
        dry_run=settings.dry_run,
    )
    result = runner.run_live_round(config)
    print(result["summary_text"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
