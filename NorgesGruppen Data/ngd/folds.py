from __future__ import annotations

import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def build_multilabel_folds(
    image_ids: list[int],
    image_to_labels: dict[int, set[int]],
    num_folds: int,
    seed: int = 42,
) -> list[list[int]]:
    rng = random.Random(seed)
    class_frequencies = Counter()
    for labels in image_to_labels.values():
        class_frequencies.update(labels)

    def rarity_score(image_id: int) -> tuple[float, int, float]:
        labels = image_to_labels.get(image_id, set())
        inverse_sum = sum(1.0 / class_frequencies[label] for label in labels if class_frequencies[label] > 0)
        return (-inverse_sum, -len(labels), rng.random())

    ordered_image_ids = sorted(image_ids, key=rarity_score)
    target_fold_size = max(len(image_ids) / max(num_folds, 1), 1.0)

    fold_images: list[list[int]] = [[] for _ in range(num_folds)]
    fold_class_counts: list[Counter[int]] = [Counter() for _ in range(num_folds)]
    fold_sizes = [0 for _ in range(num_folds)]

    for image_id in ordered_image_ids:
        labels = image_to_labels.get(image_id, set())
        best_fold_index = 0
        best_score: float | None = None

        for fold_index in range(num_folds):
            class_score = 0.0
            for label in labels:
                class_score += (fold_class_counts[fold_index][label] + 1) / class_frequencies[label]

            size_score = (fold_sizes[fold_index] + 1) / target_fold_size
            score = class_score + 0.25 * size_score

            if best_score is None or score < best_score:
                best_score = score
                best_fold_index = fold_index

        fold_images[best_fold_index].append(image_id)
        fold_sizes[best_fold_index] += 1
        fold_class_counts[best_fold_index].update(labels)

    return fold_images


def summarize_folds(
    folds: list[list[int]],
    image_to_labels: dict[int, set[int]],
) -> list[dict[str, Any]]:
    summaries: list[dict[str, Any]] = []
    for fold_index, fold_images in enumerate(folds):
        label_counts = Counter()
        for image_id in fold_images:
            label_counts.update(image_to_labels.get(image_id, set()))

        summaries.append(
            {
                "fold": fold_index,
                "num_images": len(fold_images),
                "num_distinct_classes": len(label_counts),
                "top_classes": label_counts.most_common(15),
                "rare_class_images": [
                    image_id for image_id in fold_images if any(label_counts[label] <= 2 for label in image_to_labels.get(image_id, set()))
                ][:20],
            }
        )
    return summaries


def write_fold_manifests(
    root_dir: Path,
    folds: list[list[int]],
    images_by_id: dict[int, dict[str, Any]],
    image_dir: Path,
    category_names: dict[int, str],
) -> None:
    splits_root = root_dir / "data" / "splits"
    splits_root.mkdir(parents=True, exist_ok=True)

    nc = len(category_names)
    names_lines = [f"  {category_id}: {category_names[category_id]}" for category_id in sorted(category_names)]

    for val_fold_index, val_image_ids in enumerate(folds):
        val_set = set(val_image_ids)
        train_image_ids = [
            image_id
            for fold_index, fold in enumerate(folds)
            if fold_index != val_fold_index
            for image_id in fold
        ]

        fold_dir = splits_root / f"fold_{val_fold_index}"
        fold_dir.mkdir(parents=True, exist_ok=True)

        train_lines = [
            str((image_dir / images_by_id[image_id]["file_name"]).resolve())
            for image_id in train_image_ids
        ]
        val_lines = [
            str((image_dir / images_by_id[image_id]["file_name"]).resolve())
            for image_id in val_image_ids
        ]

        (fold_dir / "train.txt").write_text("\n".join(train_lines) + "\n", encoding="utf-8")
        (fold_dir / "val.txt").write_text("\n".join(val_lines) + "\n", encoding="utf-8")

        yaml_lines = [
            f"path: {str(root_dir.resolve()).replace('\\', '/')}",
            f"train: {str((fold_dir / 'train.txt').resolve()).replace('\\', '/')}",
            f"val: {str((fold_dir / 'val.txt').resolve()).replace('\\', '/')}",
            f"nc: {nc}",
            "names:",
            *names_lines,
        ]
        (fold_dir / "data.yaml").write_text("\n".join(yaml_lines) + "\n", encoding="utf-8")

        (fold_dir / "split_summary.json").write_text(
            "{\n"
            f'  "fold": {val_fold_index},\n'
            f'  "num_train_images": {len(train_image_ids)},\n'
            f'  "num_val_images": {len(val_image_ids)}\n'
            "}\n",
            encoding="utf-8",
        )
