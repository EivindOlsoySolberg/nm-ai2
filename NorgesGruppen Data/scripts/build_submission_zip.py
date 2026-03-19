from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path


def parse_args() -> argparse.Namespace:
    project_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description="Build a submit-ready zip package.")
    parser.add_argument("--project-root", type=Path, default=project_root)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=project_root / "submission" / "config.json")
    parser.add_argument("--output", type=Path, default=project_root / "artifacts" / "submission.zip")
    parser.add_argument("--model-name", default="model.pt")
    return parser.parse_args()


def add_bytes(zip_file: zipfile.ZipFile, arcname: str, data: bytes) -> None:
    zip_file.writestr(arcname, data)


def main() -> None:
    args = parse_args()
    project_root = args.project_root.resolve()
    weights_path = args.weights.resolve()
    config_path = args.config.resolve()
    output_path = args.output.resolve()

    if not weights_path.exists():
        raise FileNotFoundError(f"Missing weights file: {weights_path}")
    if not config_path.exists():
        raise FileNotFoundError(f"Missing config file: {config_path}")

    config_payload = json.loads(config_path.read_text(encoding="utf-8"))
    config_payload["model_path"] = args.model_name

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        add_bytes(archive, "run.py", (project_root / "submission" / "run.py").read_bytes())
        add_bytes(archive, "config.json", json.dumps(config_payload, indent=2).encode("utf-8"))
        add_bytes(archive, "ngd/__init__.py", (project_root / "ngd" / "__init__.py").read_bytes())
        add_bytes(archive, "ngd/submission.py", (project_root / "ngd" / "submission.py").read_bytes())
        add_bytes(archive, args.model_name, weights_path.read_bytes())

    print(f"Wrote {output_path}")
    print(f"Model payload: {weights_path.name} -> {args.model_name}")


if __name__ == "__main__":
    main()
