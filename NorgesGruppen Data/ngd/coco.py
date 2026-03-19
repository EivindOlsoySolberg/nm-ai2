from __future__ import annotations

import json
import statistics
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)


def extract_zip_if_needed(
    zip_path: Path,
    destination: Path,
    sentinel_relative_path: str,
    force: bool = False,
) -> bool:
    sentinel = destination / sentinel_relative_path
    if sentinel.exists() and not force:
        return False

    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive:
        archive.extractall(destination)
    return True


def load_coco_annotations(annotations_path: Path) -> dict[str, Any]:
    data = load_json(annotations_path)
    data["images"] = sorted(data["images"], key=lambda item: item["id"])
    data["annotations"] = sorted(data["annotations"], key=lambda item: item["id"])
    data["categories"] = sorted(data["categories"], key=lambda item: item["id"])
    return data


def dataset_summary(coco: dict[str, Any]) -> dict[str, Any]:
    ann_counts = Counter(annotation["category_id"] for annotation in coco["annotations"])
    per_image = Counter(annotation["image_id"] for annotation in coco["annotations"])
    areas = [
        annotation["bbox"][2] * annotation["bbox"][3]
        for annotation in coco["annotations"]
        if annotation["bbox"][2] > 0 and annotation["bbox"][3] > 0
    ]

    summary = {
        "num_images": len(coco["images"]),
        "num_annotations": len(coco["annotations"]),
        "num_categories": len(coco["categories"]),
        "annotations_per_image": {
            "min": min(per_image.values()),
            "median": statistics.median(per_image.values()),
            "max": max(per_image.values()),
            "mean": round(sum(per_image.values()) / len(per_image), 2),
        },
        "bbox_area_pixels": {
            "min": min(areas),
            "median": statistics.median(areas),
            "max": max(areas),
        },
        "tail_classes": {
            "le_5": sum(1 for value in ann_counts.values() if value <= 5),
            "le_10": sum(1 for value in ann_counts.values() if value <= 10),
            "le_20": sum(1 for value in ann_counts.values() if value <= 20),
        },
        "top_classes": ann_counts.most_common(15),
    }
    return summary


def category_id_to_name(coco: dict[str, Any]) -> dict[int, str]:
    return {category["id"]: category["name"] for category in coco["categories"]}


def image_id_to_record(coco: dict[str, Any]) -> dict[int, dict[str, Any]]:
    return {image["id"]: image for image in coco["images"]}


def image_id_to_categories(coco: dict[str, Any]) -> dict[int, set[int]]:
    labels: dict[int, set[int]] = defaultdict(set)
    for annotation in coco["annotations"]:
        labels[annotation["image_id"]].add(annotation["category_id"])
    for image in coco["images"]:
        labels.setdefault(image["id"], set())
    return labels


def convert_coco_boxes_to_yolo(
    annotations_path: Path,
    image_dir: Path,
    label_dir: Path,
) -> dict[str, Any]:
    coco = load_coco_annotations(annotations_path)
    images = image_id_to_record(coco)
    annotations_by_image: dict[int, list[dict[str, Any]]] = defaultdict(list)

    for annotation in coco["annotations"]:
        annotations_by_image[annotation["image_id"]].append(annotation)

    label_dir.mkdir(parents=True, exist_ok=True)
    missing_images: list[str] = []

    for image in coco["images"]:
        image_path = image_dir / image["file_name"]
        label_path = label_dir / f"{Path(image['file_name']).stem}.txt"
        if not image_path.exists():
            missing_images.append(str(image_path))
            continue

        lines: list[str] = []
        width = float(image["width"])
        height = float(image["height"])

        for annotation in annotations_by_image.get(image["id"], []):
            x, y, box_width, box_height = annotation["bbox"]
            if box_width <= 0 or box_height <= 0:
                continue

            x_center = (x + box_width / 2.0) / width
            y_center = (y + box_height / 2.0) / height
            norm_width = box_width / width
            norm_height = box_height / height

            lines.append(
                f"{annotation['category_id']} "
                f"{x_center:.6f} {y_center:.6f} {norm_width:.6f} {norm_height:.6f}"
            )

        label_path.write_text("\n".join(lines), encoding="utf-8")

    return {
        "num_images": len(coco["images"]),
        "num_label_files": len(list(label_dir.glob("*.txt"))),
        "missing_images": missing_images,
        "categories": category_id_to_name(coco),
        "images": images,
    }
