from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ngd.metrics import evaluate_predictions


def parse_args() -> argparse.Namespace:
    project_root = PROJECT_ROOT
    parser = argparse.ArgumentParser(description="Evaluate predictions with the competition-like score.")
    parser.add_argument(
        "--annotations",
        type=Path,
        default=project_root / "data" / "raw" / "coco" / "train" / "annotations.json",
    )
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--image-list", type=Path, default=None)
    parser.add_argument("--max-dets", type=int, default=300)
    parser.add_argument("--output", type=Path, default=None)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    scores = evaluate_predictions(
        annotations_path=args.annotations.resolve(),
        predictions_path=args.predictions.resolve(),
        image_list_path=args.image_list.resolve() if args.image_list else None,
        max_dets=args.max_dets,
    )

    print(json.dumps(scores, indent=2))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(scores, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
