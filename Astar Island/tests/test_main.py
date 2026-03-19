from __future__ import annotations

import importlib.util
from pathlib import Path


def _load_main() -> object:
    module_path = Path(__file__).resolve().parents[1] / "main.py"
    spec = importlib.util.spec_from_file_location("astar_island_main", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load Astar Island main module.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_main_demo_runs(capsys: object) -> None:
    module = _load_main()
    exit_code = module.main(["--mode", "demo", "--model", "baseline"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Astar Island demo run" in captured.out
    assert "Observed cells:" in captured.out
