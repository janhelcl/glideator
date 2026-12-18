from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from ..provenance import config_sha256, file_sha256

_COMPARABILITY_FIELDS = (
    "benchmark_id",
    "dataset_fingerprint",
    "eval_set_fingerprint",
    "feature_contract",
)
_VALID_DIRECTIONS = {"lower", "higher"}


def _read_report(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Missing XC evaluation report: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise TypeError(f"XC evaluation report must contain a JSON object: {path}")
    return value


def _metric(report: dict[str, Any], name: str, *, role: str) -> float:
    metrics = report.get("metrics")
    if not isinstance(metrics, dict) or name not in metrics:
        raise ValueError(f"{role} XC report is missing metric {name!r}")
    value = metrics[name]
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f"{role} XC metric {name!r} must be finite and numeric")
    return float(value)


def validate_policy(policy: dict) -> None:
    if type(policy.get("require_candidate_onnx_parity", True)) is not bool:
        raise ValueError("require_candidate_onnx_parity must be boolean")
    limit = float(policy.get("onnx_parity_max_abs_diff", 1e-5))
    if not math.isfinite(limit) or limit < 0:
        raise ValueError("Invalid ONNX parity limit")
    rules = policy.get("rules")
    if not isinstance(rules, dict) or not rules:
        raise ValueError("promotion.rules must contain at least one metric rule")

    for metric_name, rule in rules.items():
        if metric_name == "onnx_parity":
            raise ValueError("onnx_parity is a reserved gate name")
        if not isinstance(rule, dict):
            raise TypeError(f"Promotion rule for {metric_name!r} must be a mapping")
        direction = str(rule.get("direction", ""))
        if direction not in _VALID_DIRECTIONS:
            raise ValueError(
                f"Promotion rule for {metric_name!r} has invalid direction {direction!r}"
            )
        max_regression = float(rule.get("max_absolute_regression", 0.0))
        if not math.isfinite(max_regression) or max_regression < 0:
            raise ValueError("max_absolute_regression must be non-negative")


def compare_xc_reports(
    candidate: dict[str, Any],
    reference: dict[str, Any],
    policy: dict[str, Any],
) -> dict[str, Any]:
    mismatches = [
        field
        for field in _COMPARABILITY_FIELDS
        if not candidate.get(field) or candidate.get(field) != reference.get(field)
    ]

    contract = candidate.get("feature_contract")
    if "feature_contract" not in mismatches and (
        not isinstance(contract, dict)
        or any(
            not isinstance(contract.get(key), list) or not contract[key]
            for key in (
                "weather_features",
                "site_features",
                "date_features",
                "target_names",
            )
        )
    ):
        mismatches.append("feature_contract")

    result: dict[str, Any] = {
        "policy_version": str(policy.get("version", "xc-promotion-v1")),
        "comparable": not mismatches,
        "comparability_mismatches": mismatches,
        "eligible": False,
        "gates": {},
    }
    if mismatches:
        return result

    gates: dict[str, Any] = {}
    validate_policy(policy)
    require_onnx_parity = policy.get("require_candidate_onnx_parity", True)
    if require_onnx_parity:
        parity_limit = float(policy.get("onnx_parity_max_abs_diff", 1e-5))
        exported = candidate.get("onnx", {}).get("exported") is True
        parity_value = (
            _metric(candidate, "onnx_parity_max_abs_diff", role="candidate")
            if exported
            else None
        )
        parity_passed = (
            exported and parity_value is not None and 0 <= parity_value <= parity_limit
        )
        gates["onnx_parity"] = {
            "passed": parity_passed,
            "exported": exported,
            "value": parity_value,
            "maximum": parity_limit,
        }

    for metric_name, rule in policy["rules"].items():
        direction = rule["direction"]
        max_regression = float(rule.get("max_absolute_regression", 0.0))
        candidate_value = _metric(candidate, metric_name, role="candidate")
        reference_value = _metric(reference, metric_name, role="reference")
        signed_delta = candidate_value - reference_value
        regression = signed_delta if direction == "lower" else -signed_delta
        passed = regression <= max_regression
        gates[metric_name] = {
            "passed": passed,
            "direction": direction,
            "candidate": candidate_value,
            "reference": reference_value,
            "delta_candidate_minus_reference": signed_delta,
            "regression": regression,
            "max_absolute_regression": max_regression,
        }

    result["gates"] = gates
    result["eligible"] = bool(gates) and all(
        bool(gate["passed"]) for gate in gates.values()
    )
    return result


def report_paths(config: dict) -> tuple[Path, Path, Path]:
    policy = config["promotion"]
    validate_policy(policy)
    directory = Path(config["artifact"].get("output_dir", "outputs/xc"))
    if not policy.get("reference_report"):
        raise ValueError("promotion.reference_report is required")
    paths = (
        Path(policy.get("candidate_report", directory / "evaluation.json")),
        Path(policy["reference_report"]),
        Path(policy.get("output_path", directory / "promotion.json")),
    )
    if len({path.resolve() for path in paths}) != 3:
        raise ValueError("Candidate, reference and promotion reports must be distinct")
    return paths


def validate_benchmark(config: dict, reference: dict) -> dict:
    """Check the combined workflow without loading data or importing training code."""
    identity = config["evaluation"].get("benchmark_id")
    if (
        not identity
        or identity != reference["evaluation"].get("benchmark_id")
        or config["data"] != reference["data"]
    ):
        raise ValueError("XC workflow requires the same data section and benchmark_id")
    candidate_path, reference_path, output_path = report_paths(config)
    artifact = config["artifact"]
    directory = Path(artifact.get("output_dir", "outputs/xc"))
    ref_dir = Path(
        reference["artifact"].get("output_dir", "outputs/xc/served-reference")
    )
    if (
        candidate_path.resolve() != (directory / "evaluation.json").resolve()
        or reference_path.resolve() != (ref_dir / "evaluation.json").resolve()
    ):
        raise ValueError("Promotion paths must match workflow evaluation outputs")
    if config["promotion"].get("require_candidate_onnx_parity", True):
        if artifact.get("export_onnx") is not True:
            raise ValueError("Promotion requires export_onnx")
        sizes = config["evaluation"].get("onnx_parity_sample_sizes", [1, 7, 31])
        if not sizes or any(type(size) is not int or size <= 0 for size in sizes):
            raise ValueError("ONNX parity requires positive sample sizes")
    served = Path(reference["reference"]["onnx_path"])
    if not served.is_file():
        raise FileNotFoundError(f"Missing served ONNX artifact: {served}")
    if (
        Path(config["promotion"].get("reference_onnx", served)).resolve()
        != served.resolve()
    ):
        raise ValueError("Promotion and reference ONNX paths differ")
    paths = [
        candidate_path,
        reference_path,
        output_path,
        served,
        directory / artifact.get("filename", "xc_checkpoint.pt"),
        directory / "training_history.json",
        directory / artifact.get("onnx_filename", "model.onnx"),
    ]
    if len({path.resolve() for path in paths}) != len(paths):
        raise ValueError("Workflow artifacts must have distinct paths")
    return {
        "benchmark_id": identity,
        "candidate_report": str(candidate_path),
        "reference_report": str(reference_path),
        "output_path": str(output_path),
    }


def run_xc_promotion_check(config: dict[str, Any]) -> dict[str, Any]:
    candidate_path, reference_path, output_path = report_paths(config)
    candidate = _read_report(candidate_path)
    reference = _read_report(reference_path)
    policy = config["promotion"]
    result = compare_xc_reports(candidate, reference, policy)
    result.update(
        task="xc",
        candidate_report=str(candidate_path),
        reference_report=str(reference_path),
    )
    protected = [
        candidate_path.parent / name for name in candidate.get("artifact_sha256", {})
    ]
    if "reference" in reference:
        protected.append(Path(reference["reference"]["onnx_path"]))
    if policy.get("reference_onnx"):
        protected.append(Path(policy["reference_onnx"]))
    if output_path.resolve() in {path.resolve() for path in protected}:
        raise ValueError("Promotion output would overwrite a model artifact")
    if result["comparable"]:
        if reference.get("run_kind") != "onnx-reference":
            raise ValueError("Expected a served ONNX reference report")
        if "model" in config and candidate.get("config_sha256") != config_sha256(
            config
        ):
            raise ValueError("Candidate config fingerprint mismatch")
        ref = reference["reference"]
        served = Path(policy.get("reference_onnx", ref["onnx_path"]))
        if file_sha256(served) != ref["onnx_fingerprint"]:
            raise ValueError("Served ONNX fingerprint mismatch")
        result["reference_onnx_sha256"] = ref["onnx_fingerprint"]
        if candidate.get("onnx", {}).get("exported") is True:
            name = candidate["onnx"]["filename"]
            if Path(name).name != name or name != config["artifact"].get(
                "onnx_filename", "model.onnx"
            ):
                raise ValueError("Unexpected candidate ONNX filename")
            digest = file_sha256(candidate_path.parent / name)
            if candidate.get("artifact_sha256", {}).get(name) != digest:
                raise ValueError("Candidate ONNX fingerprint mismatch")
            if _metric(candidate, "onnx_parity_checked_rows", role="candidate") <= 0:
                raise ValueError("No rows checked for ONNX parity")
            result["candidate_onnx_sha256"] = digest
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(result, indent=2, sort_keys=True), encoding="utf-8"
    )
    return result
