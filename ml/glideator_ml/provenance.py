"""Bind saved reports to their inputs without storing credentials or model bytes."""

import hashlib
import json
from pathlib import Path


def file_sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return f"sha256:{hasher.hexdigest()}"


def config_sha256(config: dict) -> str:
    # Backfill can relocate the bundle and change the tracking destination.
    inputs = {
        key: config[key]
        for key in ("task", "data", "evaluation", "model", "reference", "seed")
        if key in config
    }
    encoded = json.dumps(inputs, sort_keys=True, default=str, allow_nan=False)
    return "sha256:" + hashlib.sha256(encoded.encode()).hexdigest()


def provenance(config: dict, artifacts: list[Path]) -> dict:
    return {
        "config_sha256": config_sha256(config),
        "artifact_sha256": {path.name: file_sha256(path) for path in artifacts},
    }


def verify_backfill(config: dict, report: dict, artifacts: list[Path]) -> None:
    if report.get("task") != config["task"]:
        raise ValueError("Saved report task does not match config")
    benchmark = config["evaluation"].get("benchmark_id")
    if benchmark and report.get("benchmark_id") != benchmark:
        raise ValueError("Saved report benchmark does not match config")
    if "config_sha256" in report or "artifact_sha256" in report:
        for key, value in provenance(config, artifacts).items():
            if report.get(key) != value:
                raise ValueError(f"Saved report {key} mismatch")
    elif "model_seed" in report:
        seed = config["model"].get("seed", config.get("seed", 42))
        if report["model_seed"] != int(seed):
            raise ValueError("Saved report seed does not match config")
