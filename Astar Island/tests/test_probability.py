from astar.utils.probability import normalize_distribution


def test_normalize_distribution_enforces_floor_and_sum() -> None:
    values = normalize_distribution([1.0, 0.0, 0.0, 0.0, 0.0, 0.0], floor=0.01)

    assert len(values) == 6
    assert all(value >= 0.01 for value in values)
    assert abs(sum(values) - 1.0) < 1e-9
