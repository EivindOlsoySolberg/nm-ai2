from astar.analysis.validation import validate_prediction_tensor
from astar.utils.probability import normalize_distribution


def test_validation_accepts_valid_tensor() -> None:
    cell = normalize_distribution([1.0, 0.0, 0.0, 0.0, 0.0, 0.0], floor=0.01)
    prediction = [[cell, cell], [cell, cell]]

    result = validate_prediction_tensor(
        prediction=prediction,
        expected_height=2,
        expected_width=2,
        floor=0.01,
    )

    assert result.valid is True
    assert result.max_sum_error < 1e-9
    assert result.min_probability >= 0.01
