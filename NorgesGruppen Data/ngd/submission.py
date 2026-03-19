from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import torch
from PIL import Image
from torchvision.ops import nms
from ultralytics import YOLO


VALID_SUFFIXES = {".jpg", ".jpeg", ".png"}


@dataclass
class SubmissionConfig:
    model_path: Path
    imgsz: int = 1280
    conf: float = 0.03
    iou: float = 0.6
    max_det: int = 300
    per_image_limit: int = 300
    nms_iou: float = 0.55
    cross_class_nms_iou: float = 0.9
    tile_enabled: bool = True
    tile_trigger_long_side: int = 1800
    tile_size: int = 1536
    tile_overlap: float = 0.2
    full_image_enabled: bool = True
    use_fp16: bool = True

    @classmethod
    def from_path(cls, config_path: Path) -> "SubmissionConfig":
        payload = json.loads(config_path.read_text(encoding="utf-8"))
        payload["model_path"] = (config_path.parent / payload["model_path"]).resolve()
        return cls(**payload)


def list_image_paths(input_dir: Path) -> list[Path]:
    return sorted(
        path for path in input_dir.iterdir() if path.is_file() and path.suffix.lower() in VALID_SUFFIXES
    )


def image_id_from_path(path: Path) -> int:
    return int(path.stem.split("_")[-1])


def sliding_starts(length: int, tile_size: int, overlap: float) -> list[int]:
    if length <= tile_size:
        return [0]

    stride = max(int(tile_size * (1.0 - overlap)), 1)
    starts = list(range(0, max(length - tile_size, 0) + 1, stride))
    last_start = length - tile_size
    if starts[-1] != last_start:
        starts.append(last_start)
    return sorted(set(starts))


def tile_windows(width: int, height: int, tile_size: int, overlap: float) -> list[tuple[int, int, int, int]]:
    x_starts = sliding_starts(width, tile_size, overlap)
    y_starts = sliding_starts(height, tile_size, overlap)
    return [
        (x0, y0, min(x0 + tile_size, width), min(y0 + tile_size, height))
        for y0 in y_starts
        for x0 in x_starts
    ]


def clip_box_to_image(box: list[float], width: int, height: int) -> list[float] | None:
    x1, y1, x2, y2 = box
    x1 = max(0.0, min(float(width), x1))
    y1 = max(0.0, min(float(height), y1))
    x2 = max(0.0, min(float(width), x2))
    y2 = max(0.0, min(float(height), y2))
    if x2 <= x1 or y2 <= y1:
        return None
    return [x1, y1, x2, y2]


def xyxy_to_coco(box: list[float]) -> list[float]:
    x1, y1, x2, y2 = box
    return [x1, y1, x2 - x1, y2 - y1]


class ShelfPredictor:
    def __init__(self, config: SubmissionConfig) -> None:
        self.config = config
        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        self.model = YOLO(str(config.model_path))

    def predict_paths(self, image_paths: list[Path]) -> list[dict[str, Any]]:
        predictions: list[dict[str, Any]] = []
        for image_path in image_paths:
            predictions.extend(self.predict_image(image_path))
        return predictions

    def predict_dir(self, input_dir: Path) -> list[dict[str, Any]]:
        return self.predict_paths(list_image_paths(input_dir))

    @torch.inference_mode()
    def predict_image(self, image_path: Path) -> list[dict[str, Any]]:
        image = np.array(Image.open(image_path).convert("RGB"))
        height, width = image.shape[:2]
        image_id = image_id_from_path(image_path)

        windows = self._build_windows(width=width, height=height)
        sources = [image[y0:y1, x0:x1] for x0, y0, x1, y1 in windows]

        results = self.model.predict(
            source=sources,
            device=self.device,
            imgsz=self.config.imgsz,
            conf=self.config.conf,
            iou=self.config.iou,
            max_det=self.config.max_det,
            half=self.config.use_fp16 and self.device.startswith("cuda"),
            verbose=False,
        )

        raw_detections: list[dict[str, Any]] = []
        for result, window in zip(results, windows):
            x_offset, y_offset, _, _ = window
            boxes = result.boxes
            if boxes is None or len(boxes) == 0:
                continue

            xyxy = boxes.xyxy.detach().cpu().numpy()
            confs = boxes.conf.detach().cpu().numpy()
            classes = boxes.cls.detach().cpu().numpy().astype(int)

            for box, score, category_id in zip(xyxy, confs, classes):
                shifted_box = [
                    float(box[0] + x_offset),
                    float(box[1] + y_offset),
                    float(box[2] + x_offset),
                    float(box[3] + y_offset),
                ]
                clipped = clip_box_to_image(shifted_box, width=width, height=height)
                if clipped is None:
                    continue
                raw_detections.append(
                    {
                        "image_id": image_id,
                        "category_id": int(category_id),
                        "score": float(score),
                        "xyxy": clipped,
                    }
                )

        merged = self._merge_detections(raw_detections)
        output: list[dict[str, Any]] = []
        for detection in merged:
            output.append(
                {
                    "image_id": image_id,
                    "category_id": detection["category_id"],
                    "bbox": [round(value, 2) for value in xyxy_to_coco(detection["xyxy"])],
                    "score": round(detection["score"], 5),
                }
            )
        return output

    def _build_windows(self, width: int, height: int) -> list[tuple[int, int, int, int]]:
        windows: list[tuple[int, int, int, int]] = []
        if self.config.full_image_enabled:
            windows.append((0, 0, width, height))

        should_tile = self.config.tile_enabled and max(width, height) >= self.config.tile_trigger_long_side
        if should_tile:
            windows.extend(
                tile_windows(
                    width=width,
                    height=height,
                    tile_size=self.config.tile_size,
                    overlap=self.config.tile_overlap,
                )
            )

        deduplicated: list[tuple[int, int, int, int]] = []
        seen = set()
        for window in windows:
            if window not in seen:
                seen.add(window)
                deduplicated.append(window)
        return deduplicated

    def _merge_detections(self, detections: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not detections:
            return []

        boxes = torch.tensor([detection["xyxy"] for detection in detections], dtype=torch.float32)
        scores = torch.tensor([detection["score"] for detection in detections], dtype=torch.float32)
        labels = torch.tensor([detection["category_id"] for detection in detections], dtype=torch.int64)

        kept_indices: list[torch.Tensor] = []
        for label in labels.unique(sorted=True):
            label_mask = torch.where(labels == label)[0]
            selected = nms(boxes[label_mask], scores[label_mask], self.config.nms_iou)
            kept_indices.append(label_mask[selected])

        keep = torch.cat(kept_indices) if kept_indices else torch.empty(0, dtype=torch.int64)
        if keep.numel() == 0:
            return []

        if self.config.cross_class_nms_iou < 1.0:
            global_selected = nms(boxes[keep], scores[keep], self.config.cross_class_nms_iou)
            keep = keep[global_selected]

        keep = keep[scores[keep].argsort(descending=True)]
        keep = keep[: self.config.per_image_limit]

        merged: list[dict[str, Any]] = []
        for index in keep.tolist():
            merged.append(
                {
                    "category_id": int(labels[index].item()),
                    "score": float(scores[index].item()),
                    "xyxy": [float(value) for value in boxes[index].tolist()],
                }
            )
        return merged
