from __future__ import annotations

import argparse
import json
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="NGD submission entrypoint.")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--config", default=str(Path(__file__).with_name("config.json")))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    from ngd.submission import ShelfPredictor, SubmissionConfig

    input_dir = Path(args.input)
    output_path = Path(args.output)
    config = SubmissionConfig.from_path(Path(args.config))
    predictor = ShelfPredictor(config)
    predictions = predictor.predict_dir(input_dir)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(predictions), encoding="utf-8")


if __name__ == "__main__":
    main()
