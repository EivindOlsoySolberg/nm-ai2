from __future__ import annotations

import contextlib
import io
import json
import tempfile
from pathlib import Path
from typing import Any


def _lazy_import_pycoco() -> tuple[Any, Any]:
    try:
        import numpy as np
        from pycocotools.coco import COCO
        from pycocotools.cocoeval import COCOeval
    except ImportError as exc:
        raise RuntimeError(
            "pycocotools is required for evaluation. Install requirements-train.txt first."
        ) from exc
    return np, COCO, COCOeval


def image_ids_from_list_file(list_path: Path) -> list[int]:
    image_ids: list[int] = []
    for line in list_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        image_ids.append(int(Path(line).stem.split("_")[-1]))
    return image_ids


def filter_coco_to_image_ids(coco: dict[str, Any], keep_image_ids: set[int]) -> dict[str, Any]:
    filtered_images = [image for image in coco["images"] if image["id"] in keep_image_ids]
    filtered_annotations = [
        annotation for annotation in coco["annotations"] if annotation["image_id"] in keep_image_ids
    ]
    return {
        "images": filtered_images,
        "annotations": filtered_annotations,
        "categories": coco["categories"],
        "info": coco.get("info", {}),
        "licenses": coco.get("licenses", []),
    }


def _run_coco_eval(
    ground_truth: dict[str, Any],
    predictions: list[dict[str, Any]],
    use_cats: bool,
    max_dets: int,
) -> float:
    if not predictions:
        return 0.0

    np, COCO, COCOeval = _lazy_import_pycoco()

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_dir_path = Path(tmp_dir)
        gt_path = tmp_dir_path / "ground_truth.json"
        pred_path = tmp_dir_path / "predictions.json"
        gt_path.write_text(json.dumps(ground_truth), encoding="utf-8")
        pred_path.write_text(json.dumps(predictions), encoding="utf-8")

        with contextlib.redirect_stdout(io.StringIO()):
            coco_gt = COCO(str(gt_path))
            coco_dt = coco_gt.loadRes(str(pred_path))
            evaluator = COCOeval(coco_gt, coco_dt, iouType="bbox")
            evaluator.params.iouThrs = np.array([0.5], dtype=np.float32)
            evaluator.params.maxDets = [1, 10, max_dets]
            evaluator.params.useCats = 1 if use_cats else 0
            evaluator.evaluate()
            evaluator.accumulate()
            evaluator.summarize()

        return float(evaluator.stats[0])


def evaluate_predictions(
    annotations_path: Path,
    predictions_path: Path,
    image_list_path: Path | None = None,
    max_dets: int = 300,
) -> dict[str, float]:
    with annotations_path.open("r", encoding="utf-8") as handle:
        ground_truth = json.load(handle)
    with predictions_path.open("r", encoding="utf-8") as handle:
        predictions = json.load(handle)

    if image_list_path is not None:
        keep_image_ids = set(image_ids_from_list_file(image_list_path))
        ground_truth = filter_coco_to_image_ids(ground_truth, keep_image_ids)
        predictions = [
            prediction for prediction in predictions if prediction["image_id"] in keep_image_ids
        ]

    detection_ap = _run_coco_eval(ground_truth, predictions, use_cats=False, max_dets=max_dets)
    classification_ap = _run_coco_eval(ground_truth, predictions, use_cats=True, max_dets=max_dets)
    final_score = 0.7 * detection_ap + 0.3 * classification_ap

    return {
        "detection_ap50": detection_ap,
        "classification_ap50": classification_ap,
        "competition_score": final_score,
    }
