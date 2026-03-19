from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path

_MAX_UNCOMPRESSED_BYTES = 420 * 1024 * 1024
_MAX_FILES = 1000
_MAX_PYTHON_FILES = 10
_MAX_WEIGHT_FILES = 3
_MAX_WEIGHT_BYTES = 420 * 1024 * 1024
_WEIGHT_SUFFIXES = {".pt", ".pth", ".onnx", ".safetensors", ".npy"}
_ALLOWED_SUFFIXES = {".py", ".json", ".yaml", ".yml", ".cfg"} | _WEIGHT_SUFFIXES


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


def validate_zip(output_path: Path) -> None:
    errors: list[str] = []
    total_uncompressed = 0
    total_files = 0
    python_files = 0
    weight_files = 0
    weight_bytes = 0
    has_run_py = False

    with zipfile.ZipFile(output_path, "r") as archive:
        for info in archive.infolist():
            name = info.filename
            suffix = Path(name).suffix.lower()
            size = info.file_size

            if suffix not in _ALLOWED_SUFFIXES:
                errors.append(f"Disallowed file type: {name}")

            total_uncompressed += size
            total_files += 1

            if name == "run.py":
                has_run_py = True
            elif "/" in name and name.split("/")[0] == "run.py":
                errors.append("run.py must be at the zip root, not inside a subfolder")

            if suffix == ".py":
                python_files += 1
            if suffix in _WEIGHT_SUFFIXES:
                weight_files += 1
                weight_bytes += size

    if not has_run_py:
        errors.append("run.py not found at zip root")
    if total_uncompressed > _MAX_UNCOMPRESSED_BYTES:
        errors.append(
            f"Uncompressed size {total_uncompressed / 1024 / 1024:.1f} MB exceeds {_MAX_UNCOMPRESSED_BYTES // 1024 // 1024} MB limit"
        )
    if total_files > _MAX_FILES:
        errors.append(f"File count {total_files} exceeds {_MAX_FILES} limit")
    if python_files > _MAX_PYTHON_FILES:
        errors.append(f"Python file count {python_files} exceeds {_MAX_PYTHON_FILES} limit")
    if weight_files > _MAX_WEIGHT_FILES:
        errors.append(f"Weight file count {weight_files} exceeds {_MAX_WEIGHT_FILES} limit")
    if weight_bytes > _MAX_WEIGHT_BYTES:
        errors.append(
            f"Weight size {weight_bytes / 1024 / 1024:.1f} MB exceeds {_MAX_WEIGHT_BYTES // 1024 // 1024} MB limit"
        )

    if errors:
        raise ValueError("Submission zip validation failed:\n" + "\n".join(f"  - {e}" for e in errors))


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
        add_bytes(archive, "ngd/utils.py", (project_root / "ngd" / "utils.py").read_bytes())
        add_bytes(archive, "ngd/submission.py", (project_root / "ngd" / "submission.py").read_bytes())
        add_bytes(archive, args.model_name, weights_path.read_bytes())

    validate_zip(output_path)

    print(f"Wrote {output_path}")
    print(f"Model payload: {weights_path.name} -> {args.model_name}")


if __name__ == "__main__":
    main()
