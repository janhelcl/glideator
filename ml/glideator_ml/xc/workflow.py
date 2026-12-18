from __future__ import annotations

from typing import Any

from .data import load_xc_data
from .promotion import run_xc_promotion_check, validate_benchmark
from .reference import run_xc_onnx_reference
from .run import run_xc


def run_xc_benchmark_workflow(
    candidate_config: dict[str, Any],
    reference_config: dict[str, Any],
) -> dict[str, Any]:
    """Run reference, candidate and promotion against one prepared data snapshot."""

    validate_benchmark(candidate_config, reference_config)
    prepared_data = load_xc_data(candidate_config["data"])
    reference_report = run_xc_onnx_reference(
        reference_config, prepared_data=prepared_data
    )
    candidate_report = run_xc(candidate_config, prepared_data=prepared_data)
    promotion_report = run_xc_promotion_check(candidate_config)

    return {
        "task": "xc",
        "workflow": "reference-candidate-promotion",
        "eligible": bool(promotion_report["eligible"]),
        "reference": reference_report,
        "candidate": candidate_report,
        "promotion": promotion_report,
    }
