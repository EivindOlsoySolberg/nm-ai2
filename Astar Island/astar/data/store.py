from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..types import SimulationObservation


class ObservationStore:
    def __init__(self, base_path: Path | None = None) -> None:
        root = base_path or Path(__file__).resolve().parent
        self.base_path = root
        self.cache_path = self.base_path / "cache"
        self.predictions_path = self.base_path / "predictions"
        self.reports_path = self.base_path / "reports"
        self.runs_path = self.base_path / "runs"
        self.cache_path.mkdir(parents=True, exist_ok=True)
        self.predictions_path.mkdir(parents=True, exist_ok=True)
        self.reports_path.mkdir(parents=True, exist_ok=True)
        self.runs_path.mkdir(parents=True, exist_ok=True)

    def save_observation(
        self, round_id: str, seed_index: int, observation: SimulationObservation
    ) -> Path:
        seed_path = self.cache_path / round_id / f"seed_{seed_index}"
        seed_path.mkdir(parents=True, exist_ok=True)
        file_path = seed_path / f"observation_{len(list(seed_path.glob('*.json'))):03d}.json"
        file_path.write_text(
            json.dumps(observation.to_dict(), indent=2),
            encoding="utf-8",
        )
        return file_path

    def load_observations(self, round_id: str, seed_index: int) -> list[dict[str, Any]]:
        seed_path = self.cache_path / round_id / f"seed_{seed_index}"
        if not seed_path.exists():
            return []
        payloads: list[dict[str, Any]] = []
        for file_path in sorted(seed_path.glob("*.json")):
            payloads.append(json.loads(file_path.read_text(encoding="utf-8")))
        return payloads

    def save_run(self, name: str, payload: dict[str, Any]) -> Path:
        timestamp = datetime.now(tz=timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        file_path = self.runs_path / f"{timestamp}_{name}.json"
        file_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return file_path

    def create_prediction_run_dir(self, round_id: str) -> Path:
        timestamp = datetime.now(tz=timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        run_dir = self.predictions_path / round_id / timestamp
        run_dir.mkdir(parents=True, exist_ok=True)
        return run_dir

    def save_prediction(
        self,
        run_dir: Path,
        round_id: str,
        seed_index: int,
        prediction: list[list[list[float]]],
        metadata: dict[str, Any],
    ) -> Path:
        file_path = run_dir / f"seed_{seed_index}_prediction.json"
        payload = {
            "round_id": round_id,
            "seed_index": seed_index,
            "height": len(prediction),
            "width": len(prediction[0]) if prediction else 0,
            "classes": 6,
            "metadata": metadata,
            "prediction": prediction,
        }
        file_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return file_path

    def list_prediction_files(self, run_dir: Path) -> list[Path]:
        return sorted(run_dir.glob("seed_*_prediction.json"))

    def latest_prediction_run_dir(self, round_id: str | None = None) -> Path | None:
        base = self.predictions_path if round_id is None else self.predictions_path / round_id
        if not base.exists():
            return None

        candidates = [path for path in base.rglob("*") if path.is_dir()]
        candidates = [path for path in candidates if list(path.glob("seed_*_prediction.json"))]
        if not candidates:
            return None
        return max(candidates, key=lambda path: path.stat().st_mtime)

    def load_prediction_file(self, file_path: Path) -> dict[str, Any]:
        return json.loads(file_path.read_text(encoding="utf-8"))

    def create_report_dir(self, round_id: str) -> Path:
        timestamp = datetime.now(tz=timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        report_dir = self.reports_path / round_id / timestamp
        report_dir.mkdir(parents=True, exist_ok=True)
        return report_dir

    def save_report(
        self, report_dir: Path, name: str, html: str, metadata: dict[str, Any]
    ) -> Path:
        html_path = report_dir / f"{name}.html"
        html_path.write_text(html, encoding="utf-8")

        metadata_path = report_dir / f"{name}.json"
        metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        return html_path
