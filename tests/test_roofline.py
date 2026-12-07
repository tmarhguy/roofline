import math

import pytest

from app.roofline import analyze


@pytest.mark.parametrize(
    ("peak", "bw", "ai", "attainable", "bottleneck", "util", "ridge"),
    [
        (20, 500, 8, 4.0, "memory", 20.0, 40.0),
        (20, 500, 100, 20.0, "compute", 100.0, 40.0),
        (20, 500, 40, 20.0, "compute", 100.0, 40.0),  # exactly at the ridge point
    ],
)
def test_analyze_valid(peak, bw, ai, attainable, bottleneck, util, ridge):
    result = analyze(peak, bw, ai)
    assert result["attainable_tflops"] == pytest.approx(attainable)
    assert result["bottleneck"] == bottleneck
    assert result["compute_utilization_percent"] == pytest.approx(util)
    assert result["ridge_point"] == pytest.approx(ridge)


def test_ridge_point_with_float_rounding_is_compute():
    # Floating-point noise just below the ridge must not flip it to "memory".
    result = analyze(20, 500, 40 * (1 - 1e-12))
    assert result["bottleneck"] == "compute"


@pytest.mark.parametrize(
    ("peak", "bw", "ai"),
    [
        (20, 0, 8),
        (20, 500, -1),
        (0, 500, 8),
        (math.inf, 500, 8),
        (20, math.inf, 8),
        (20, 500, math.inf),
        (-math.inf, 500, 8),
        (math.nan, 500, 8),
        (20, math.nan, 8),
        (20, 500, math.nan),
        ("20", 500, 8),
        (True, 500, 8),
        (20, 1e-308, 8),
    ],
)
def test_analyze_rejects_invalid(peak, bw, ai):
    with pytest.raises(ValueError):
        analyze(peak, bw, ai)
