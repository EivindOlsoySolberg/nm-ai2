from astar.analysis.render_html import build_visual_report_html


def test_build_visual_report_html_contains_svg() -> None:
    prediction_payload = {
        "round_id": "round-1",
        "seed_index": 0,
        "height": 2,
        "width": 2,
        "prediction": [
            [[0.80, 0.05, 0.05, 0.04, 0.03, 0.03], [0.10, 0.50, 0.10, 0.10, 0.10, 0.10]],
            [[0.10, 0.10, 0.50, 0.10, 0.10, 0.10], [0.05, 0.05, 0.05, 0.10, 0.65, 0.10]],
        ],
        "metadata": {
            "queries_used": 1,
            "validation": {"min_probability": 0.03, "max_sum_error": 0.0},
            "report": {"observed_cells": 4},
            "query_plan": [{"x": 0, "y": 0, "w": 2, "h": 2, "reason": "test"}],
            "initial_grid": [[10, 11], [4, 5]],
            "initial_settlements": [{"x": 1, "y": 0, "has_port": True}],
        },
    }
    html = build_visual_report_html(
        round_id="round-1",
        prediction_dir="C:/tmp/preds",
        seed_sections=[
            {
                "prediction_file": "seed_0_prediction.json",
                "prediction_payload": prediction_payload,
                "observations": [{"viewport": {"x": 0, "y": 0, "w": 2, "h": 2}}],
                "debug_json": "{}",
            }
        ],
    )

    assert "<svg" in html
    assert "Seed 0" in html
    assert "Predicted argmax" in html
