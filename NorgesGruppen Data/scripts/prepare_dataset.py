from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ngd.coco import (
    convert_coco_boxes_to_yolo,
    dataset_summary,
    extract_zip_if_needed,
    load_coco_annotations,
    write_json,
)
from ngd.folds import build_multilabel_folds, summarize_folds, write_fold_manifests
from ngd.reference import build_reference_matches, load_product_metadata


def parse_args() -> argparse.Namespace:
    project_root = PROJECT_ROOT
    default_coco_zip = Path.home() / "Downloads" / "NM_NGD_coco_dataset.zip"
    default_products_zip = Path.home() / "Downloads" / "NM_NGD_product_images.zip"

    parser = argparse.ArgumentParser(description="Prepare the NGD dataset for training.")
    parser.add_argument("--project-root", type=Path, default=project_root)
    parser.add_argument("--coco-zip", type=Path, default=default_coco_zip)
    parser.add_argument("--products-zip", type=Path, default=default_products_zip)
    parser.add_argument("--num-folds", type=int, default=5)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--force-extract", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    project_root = args.project_root.resolve()

    raw_coco_root = project_root / "data" / "raw" / "coco"
    raw_products_root = project_root / "data" / "raw" / "product_images"
    annotations_path = raw_coco_root / "train" / "annotations.json"
    image_dir = raw_coco_root / "train" / "images"
    label_dir = raw_coco_root / "train" / "labels"
    metadata_dir = project_root / "data" / "processed" / "metadata"

    if not args.coco_zip.exists():
        raise FileNotFoundError(f"Missing COCO zip: {args.coco_zip}")

    extract_zip_if_needed(
        zip_path=args.coco_zip,
        destination=raw_coco_root,
        sentinel_relative_path="train/annotations.json",
        force=args.force_extract,
    )

    if args.products_zip.exists():
        extract_zip_if_needed(
            zip_path=args.products_zip,
            destination=raw_products_root,
            sentinel_relative_path="metadata.json",
            force=args.force_extract,
        )

    conversion_summary = convert_coco_boxes_to_yolo(
        annotations_path=annotations_path,
        image_dir=image_dir,
        label_dir=label_dir,
    )

    if conversion_summary["missing_images"]:
        raise RuntimeError(
            f"COCO extraction is incomplete. Missing {len(conversion_summary['missing_images'])} image files."
        )

    coco = load_coco_annotations(annotations_path)
    categories = coco["categories"]
    category_names = {category["id"]: category["name"] for category in categories}
    images_by_id = {image["id"]: image for image in coco["images"]}
    image_to_labels = {image_id: set() for image_id in images_by_id}
    for annotation in coco["annotations"]:
        image_to_labels[annotation["image_id"]].add(annotation["category_id"])

    folds = build_multilabel_folds(
        image_ids=sorted(images_by_id),
        image_to_labels=image_to_labels,
        num_folds=args.num_folds,
        seed=args.seed,
    )
    write_fold_manifests(
        root_dir=project_root,
        folds=folds,
        images_by_id=images_by_id,
        image_dir=image_dir,
        category_names=category_names,
    )

    summary_payload = dataset_summary(coco)
    summary_payload["folds"] = summarize_folds(folds, image_to_labels)
    write_json(metadata_dir / "dataset_summary.json", summary_payload)
    write_json(
        metadata_dir / "categories.json",
        [{"id": category["id"], "name": category["name"]} for category in categories],
    )

    metadata_path = raw_products_root / "metadata.json"
    if metadata_path.exists():
        products_metadata = load_product_metadata(metadata_path)
        matches = build_reference_matches(categories, products_metadata["products"])
        write_json(metadata_dir / "reference_matches.json", matches)

    print(f"Prepared dataset in {project_root}")
    print(f"Images: {len(coco['images'])}")
    print(f"Annotations: {len(coco['annotations'])}")
    print(f"Categories: {len(coco['categories'])}")
    print(f"Folds: {args.num_folds}")


if __name__ == "__main__":
    main()
