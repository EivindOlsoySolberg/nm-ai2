from astar.experiments.runner import ExperimentConfig, ExperimentRunner


def test_probabilistic_demo_prediction_shape() -> None:
    runner = ExperimentRunner.from_defaults()
    result = runner.run_demo(ExperimentConfig(model_name="probabilistic"))
    prediction = result["prediction"]

    assert len(prediction) == 12
    assert len(prediction[0]) == 12
    assert len(prediction[0][0]) == 6
