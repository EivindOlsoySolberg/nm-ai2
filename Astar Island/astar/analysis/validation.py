from __future__ import annotations

from dataclasses import dataclass, field

from ..types import ProbabilityGrid


@dataclass(slots=True)
class PredictionValidationResult:
    valid: bool
    height: int
    width: int
    min_probability: float
    max_sum_error: float
    issues: list[str] = field(default_factory=list)


def validate_prediction_tensor(
    prediction: ProbabilityGrid,
    expected_height: int,
    expected_width: int,
    floor: float,
    tolerance: float = 0.01,
) -> PredictionValidationResult:
    """Validate submit-ready tensors before saving or sending them to the API."""

    issues: list[str] = []
    min_probability = 1.0
    max_sum_error = 0.0
    floor_epsilon = 1e-9

    if len(prediction) != expected_height:
        issues.append(f"Expected {expected_height} rows, got {len(prediction)}.")
        return PredictionValidationResult(
            valid=False,
            height=len(prediction),
            width=0,
            min_probability=0.0,
            max_sum_error=1.0,
            issues=issues,
        )

    width = expected_width if prediction else 0
    for y, row in enumerate(prediction):
        if len(row) != expected_width:
            issues.append(f"Row {y}: expected {expected_width} columns, got {len(row)}.")
            continue
        for x, cell in enumerate(row):
            if len(cell) != 6:
                issues.append(f"Cell ({y},{x}): expected 6 probabilities, got {len(cell)}.")
                continue
            cell_sum = sum(cell)
            sum_error = abs(cell_sum - 1.0)
            max_sum_error = max(max_sum_error, sum_error)
            min_probability = min(min_probability, min(cell))

            if sum_error > tolerance:
                issues.append(
                    f"Cell ({y},{x}): probabilities sum to {cell_sum:.6f}, expected 1.0."
                )
            if any(value < 0.0 for value in cell):
                issues.append(f"Cell ({y},{x}): negative probability encountered.")
            if any(value < (floor - floor_epsilon) for value in cell):
                issues.append(
                    f"Cell ({y},{x}): probability below floor {floor:.4f} encountered."
                )

    return PredictionValidationResult(
        valid=not issues,
        height=expected_height,
        width=width,
        min_probability=min_probability,
        max_sum_error=max_sum_error,
        issues=issues,
    )
