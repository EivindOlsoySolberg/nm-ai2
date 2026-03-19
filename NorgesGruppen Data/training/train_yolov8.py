from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    project_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description="Train YOLOv8 on the NGD dataset.")
    parser.add_argument("--project-root", type=Path, default=project_root)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--fold", type=int, default=0)
    parser.add_argument("--weights", type=Path, default=None)
    parser.add_argument("--device", default="0")
    return parser.parse_args()


def load_config(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def build_run_name(config: dict[str, Any], fold: int) -> str:
    return f"{config['run_name']}_fold{fold}"


def main() -> None:
    args = parse_args()
    from ultralytics import YOLO

    project_root = args.project_root.resolve()
    config = load_config(args.config.resolve())
    fold_dir = project_root / "data" / "splits" / f"fold_{args.fold}"
    data_yaml = fold_dir / "data.yaml"
    if not data_yaml.exists():
        raise FileNotFoundError(
            f"Missing split file: {data_yaml}. Run scripts/prepare_dataset.py first."
        )

    base_weights = str(args.weights.resolve()) if args.weights else config["model"]
    model = YOLO(base_weights)

    train_args = {
        "data": str(data_yaml.resolve()),
        "imgsz": config["imgsz"],
        "epochs": config["epochs"],
        "batch": config["batch"],
        "workers": config["workers"],
        "patience": config["patience"],
        "optimizer": config["optimizer"],
        "lr0": config["lr0"],
        "lrf": config["lrf"],
        "weight_decay": config["weight_decay"],
        "warmup_epochs": config["warmup_epochs"],
        "close_mosaic": config["close_mosaic"],
        "box": config["box"],
        "cls": config["cls"],
        "dfl": config["dfl"],
        "hsv_h": config["hsv_h"],
        "hsv_s": config["hsv_s"],
        "hsv_v": config["hsv_v"],
        "degrees": config["degrees"],
        "translate": config["translate"],
        "scale": config["scale"],
        "shear": config["shear"],
        "perspective": config["perspective"],
        "flipud": config["flipud"],
        "fliplr": config["fliplr"],
        "mosaic": config["mosaic"],
        "mixup": config["mixup"],
        "copy_paste": config["copy_paste"],
        "erasing": config["erasing"],
        "cos_lr": config["cos_lr"],
        "cache": config["cache"],
        "seed": config["seed"],
        "deterministic": config["deterministic"],
        "save_period": config["save_period"],
        "device": args.device,
        "project": str((project_root / "runs" / "detect").resolve()),
        "name": build_run_name(config, args.fold),
        "exist_ok": True,
        "pretrained": True,
        "verbose": True,
    }

    print("Training with configuration:")
    print(json.dumps(train_args, indent=2))
    model.train(**train_args)


if __name__ == "__main__":
    main()
