from __future__ import annotations

import json
from copy import deepcopy

import pytest

from glideator_ml.provenance import file_sha256, provenance
from glideator_ml.xc.promotion import compare_xc_reports, run_xc_promotion_check


def _report() -> dict:
    return {
        "benchmark_id": "xc-temporal-2024-v1",
        "dataset_fingerprint": "sha256:data",
        "eval_set_fingerprint": "sha256:eval",
        "feature_contract": {
            "weather_features": ["w1", "w2"],
            "site_features": ["latitude", "longitude", "altitude"],
            "date_features": ["weekend", "year", "day_of_year_sin", "day_of_year_cos"],
            "target_names": [f"XC{value}" for value in range(0, 101, 10)],
        },
        "onnx": {"exported": True},
        "metrics": {
            "bce_macro": 0.30,
            "brier_macro": 0.09,
            "roc_auc_macro": 0.75,
            "onnx_parity_max_abs_diff": 1e-7,
        },
    }


def _policy() -> dict:
    return {
        "version": "xc-promotion-v1",
        "require_candidate_onnx_parity": True,
        "onnx_parity_max_abs_diff": 1e-5,
        "rules": {
            "bce_macro": {
                "direction": "lower",
                "max_absolute_regression": 0.0,
            },
            "brier_macro": {
                "direction": "lower",
                "max_absolute_regression": 0.0,
            },
            "roc_auc_macro": {
                "direction": "higher",
                "max_absolute_regression": 0.0,
            },
        },
    }


def test_promotion_gate_accepts_comparable_non_regressing_candidate() -> None:
    reference = _report()
    candidate = deepcopy(reference)
    candidate["metrics"]["bce_macro"] = 0.29
    candidate["metrics"]["brier_macro"] = 0.08
    candidate["metrics"]["roc_auc_macro"] = 0.76

    result = compare_xc_reports(candidate, reference, _policy())

    assert result["comparable"] is True
    assert result["eligible"] is True
    assert all(gate["passed"] for gate in result["gates"].values())


def test_promotion_gate_reports_quality_regression() -> None:
    reference = _report()
    candidate = deepcopy(reference)
    candidate["metrics"]["brier_macro"] = 0.10

    result = compare_xc_reports(candidate, reference, _policy())

    assert result["comparable"] is True
    assert result["eligible"] is False
    assert result["gates"]["brier_macro"]["passed"] is False
    assert result["gates"]["brier_macro"]["regression"] > 0


def test_promotion_gate_refuses_different_benchmark_identity() -> None:
    reference = _report()
    candidate = deepcopy(reference)
    candidate["eval_set_fingerprint"] = "sha256:other-eval"

    result = compare_xc_reports(candidate, reference, _policy())

    assert result["comparable"] is False
    assert result["eligible"] is False
    assert result["comparability_mismatches"] == ["eval_set_fingerprint"]
    assert result["gates"] == {}


def test_promotion_gate_requires_verified_candidate_onnx() -> None:
    reference = _report()
    candidate = deepcopy(reference)
    candidate["onnx"]["exported"] = False
    candidate["metrics"].pop("onnx_parity_max_abs_diff")

    result = compare_xc_reports(candidate, reference, _policy())

    assert result["eligible"] is False
    assert result["gates"]["onnx_parity"]["passed"] is False


def test_missing_identity_is_not_a_match():
    for key in (
        "benchmark_id",
        "dataset_fingerprint",
        "eval_set_fingerprint",
        "feature_contract",
    ):
        report = _report()
        del report[key]
        assert not compare_xc_reports(report, report, _policy())["comparable"]


@pytest.mark.parametrize("value", [True, float("-inf"), float("nan")])
def test_invalid_metrics_are_rejected(value):
    candidate = _report()
    candidate["metrics"]["bce_macro"] = value
    with pytest.raises(ValueError, match="finite"):
        compare_xc_reports(candidate, _report(), _policy())


def test_quality_rule_cannot_overwrite_parity_gate():
    policy = _policy()
    policy["rules"]["onnx_parity"] = {"direction": "lower"}
    with pytest.raises(ValueError, match="reserved"):
        compare_xc_reports(_report(), _report(), policy)


def test_promotion_verifies_saved_model_bytes_and_configuration(tmp_path):
    served = tmp_path / "served.onnx"
    served.write_bytes(b"served")
    model = tmp_path / "model.onnx"
    model.write_bytes(b"candidate")
    reference_path = tmp_path / "reference.json"
    reference = _report()
    reference.update(
        run_kind="onnx-reference",
        reference={"onnx_path": str(served), "onnx_fingerprint": file_sha256(served)},
    )
    reference_path.write_text(json.dumps(reference))
    config = {
        "task": "xc",
        "model": {"seed": 42},
        "artifact": {"output_dir": str(tmp_path)},
        "promotion": {**_policy(), "reference_report": str(reference_path)},
    }
    candidate = _report()
    candidate.update(provenance(config, [model]))
    candidate["onnx"]["filename"] = model.name
    candidate["metrics"]["onnx_parity_checked_rows"] = 7
    (tmp_path / "evaluation.json").write_text(json.dumps(candidate))
    result = run_xc_promotion_check(config)
    assert result["eligible"]
    assert result["candidate_onnx_sha256"] == file_sha256(model)
    config["model"]["seed"] = 43
    with pytest.raises(ValueError, match="config fingerprint"):
        run_xc_promotion_check(config)
    config["model"]["seed"] = 42
    model.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Candidate ONNX"):
        run_xc_promotion_check(config)
    served.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Served ONNX"):
        run_xc_promotion_check(config)


@pytest.mark.parametrize("sizes", [(), (0,), (-1, 2)])
def test_parity_requires_positive_samples(sizes):
    from types import SimpleNamespace

    from glideator_ml.xc.onnx import verify_onnx_parity

    with pytest.raises(ValueError, match="positive sample sizes"):
        verify_onnx_parity(
            None, None, SimpleNamespace(empty=False), None, sample_sizes=sizes
        )
