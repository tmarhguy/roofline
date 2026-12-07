"""Roofline performance model.

Units: compute in TFLOPS, bandwidth in GB/s, arithmetic intensity in FLOP/byte.
"""

import math


def _validate(name: str, value: float) -> None:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(f"{name} must be a number")
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be a finite number greater than 0")


def analyze(
    peak_tflops: float,
    memory_bandwidth_gbps: float,
    arithmetic_intensity: float,
) -> dict:
    """Return attainable performance and the limiting resource for a workload."""
    _validate("peak_tflops", peak_tflops)
    _validate("memory_bandwidth_gbps", memory_bandwidth_gbps)
    _validate("arithmetic_intensity", arithmetic_intensity)

    memory_roof_tflops = memory_bandwidth_gbps * arithmetic_intensity / 1000
    attainable_tflops = min(peak_tflops, memory_roof_tflops)
    ridge_point = 1000 * peak_tflops / memory_bandwidth_gbps
    utilization_percent = attainable_tflops / peak_tflops * 100

    results = (
        memory_roof_tflops,
        attainable_tflops,
        ridge_point,
        utilization_percent,
    )
    if not all(math.isfinite(value) for value in results):
        raise ValueError("inputs produce non-finite roofline results")

    if memory_roof_tflops < peak_tflops and not math.isclose(
        memory_roof_tflops, peak_tflops, rel_tol=1e-9
    ):
        bottleneck = "memory"
    else:
        bottleneck = "compute"

    return {
        "attainable_tflops": attainable_tflops,
        "bottleneck": bottleneck,
        "compute_utilization_percent": utilization_percent,
        "ridge_point": ridge_point,
    }
