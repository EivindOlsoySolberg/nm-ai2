from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def parse_args() -> argparse.Namespace:
    project_root = PROJECT_ROOT
    parser = argparse.ArgumentParser(description="Run local inference on an explicit image list.")
    parser.add_argument("--config", type=Path, default=project_root / "submission" / "config.json")
    parser.add_argument("--images-file", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    from ngd.submission import ShelfPredictor, SubmissionConfig

    image_paths = [
        Path(line.strip())
        for line in args.images_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    config = SubmissionConfig.from_path(args.config.resolve())
    predictor = ShelfPredictor(config)
    predictions = predictor.predict_paths(image_paths)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(predictions), encoding="utf-8")
    print(f"Wrote {len(predictions)} predictions to {args.output}")


if __name__ == "__main__":
    main()
