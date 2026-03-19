from __future__ import annotations

import difflib
import json
import re
from pathlib import Path
from typing import Any


def normalize_product_name(name: str) -> str:
    normalized = name.lower().replace("&", " and ")
    normalized = normalized.replace("ø", "o").replace("æ", "ae").replace("å", "a")
    normalized = re.sub(r"[^a-z0-9]+", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized


def build_reference_matches(
    categories: list[dict[str, Any]],
    products: list[dict[str, Any]],
    fuzzy_cutoff: float = 0.92,
) -> list[dict[str, Any]]:
    products_with_images = [product for product in products if product.get("has_images")]
    normalized_products = {
        product["product_code"]: normalize_product_name(product["product_name"])
        for product in products_with_images
    }

    reverse_index: dict[str, list[dict[str, Any]]] = {}
    for product in products_with_images:
        reverse_index.setdefault(normalized_products[product["product_code"]], []).append(product)

    normalized_names = list(reverse_index.keys())
    matches: list[dict[str, Any]] = []

    for category in categories:
        normalized_category = normalize_product_name(category["name"])
        matched_products = reverse_index.get(normalized_category)
        match_type = "exact"
        score = 1.0

        if matched_products is None:
            nearest = difflib.get_close_matches(
                normalized_category,
                normalized_names,
                n=1,
                cutoff=fuzzy_cutoff,
            )
            if nearest:
                matched_products = reverse_index[nearest[0]]
                match_type = "fuzzy"
                score = difflib.SequenceMatcher(None, normalized_category, nearest[0]).ratio()
            else:
                matched_products = []
                match_type = "missing"
                score = 0.0

        matches.append(
            {
                "category_id": category["id"],
                "category_name": category["name"],
                "normalized_category_name": normalized_category,
                "match_type": match_type,
                "score": round(score, 4),
                "matched_products": [
                    {
                        "product_code": product["product_code"],
                        "product_name": product["product_name"],
                        "annotation_count": product.get("annotation_count"),
                        "corrected_count": product.get("corrected_count"),
                        "image_types": product.get("image_types", []),
                    }
                    for product in matched_products
                ],
            }
        )

    return matches


def load_product_metadata(metadata_path: Path) -> dict[str, Any]:
    with metadata_path.open("r", encoding="utf-8") as handle:
        return json.load(handle)
