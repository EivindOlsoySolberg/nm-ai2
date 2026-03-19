from __future__ import annotations

import argparse
from typing import Sequence

from astar.config import LiveSettings
from astar.experiments.runner import ExperimentConfig, ExperimentRunner
from astar.utils.logging_utils import configure_logging


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run Astar Island experiments locally or against the live API."
    )
    parser.add_argument(
        "--mode",
        choices=("demo", "live"),
        default="demo",
        help="Use a local dry-run demo or the live API.",
    )
    parser.add_argument(
        "--model",
        choices=("baseline", "rule_based", "probabilistic"),
        default="baseline",
        help="Prediction model to use.",
    )
    parser.add_argument(
        "--queries-per-seed",
        type=int,
        default=2,
        help="Maximum observation queries to use per seed in live mode.",
    )
    parser.add_argument(
        "--round-id",
        default=None,
        help="Optional round id. If omitted in live mode, the active round is used.",
    )
    parser.add_argument(
        "--save",
        action="store_true",
        help="Persist experiment artifacts to astar/data/runs/ and observations to cache.",
    )
    parser.add_argument(
        "--submit",
        action="store_true",
        help="Submit live predictions after generating them.",
    )
    parser.add_argument(
        "--floor",
        type=float,
        default=0.01,
        help="Probability floor applied to every class.",
    )
    parser.add_argument(
        "--viewport-size",
        type=int,
        default=15,
        help="Viewport size for live observations.",
    )
    parser.add_argument(
        "--max-total-queries",
        type=int,
        default=None,
        help="Optional cap on how many remaining team queries this run may consume.",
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
    runner = ExperimentRunner.from_defaults(
        access_token=settings.access_token,
        base_url=settings.base_url,
        output_root=settings.output_root,
    )

    config = ExperimentConfig(
        model_name=args.model,
        queries_per_seed=max(1, args.queries_per_seed),
        save_outputs=args.save,
        submit_predictions=args.submit,
        round_id=args.round_id,
        probability_floor=args.floor,
        viewport_size=args.viewport_size,
        max_total_queries=args.max_total_queries,
        dry_run=not args.submit,
    )

    if args.mode == "demo":
        result = runner.run_demo(config)
    else:
        result = runner.run_live_round(config)

    print(result["summary_text"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
