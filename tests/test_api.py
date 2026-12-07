import re

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

VALID = {"peak_tflops": 20, "memory_bandwidth_gbps": 500, "arithmetic_intensity": 8}


def metric_value(text: str, name: str, labels: str = "") -> float:
    pattern = rf"^{re.escape(name)}{re.escape(labels)} ([0-9.eE+-]+)$"
    match = re.search(pattern, text, re.MULTILINE)
    assert match, f"{name}{labels} not found in /metrics"
    return float(match.group(1))


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_index_serves_html():
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "GPU Roofline Lab" in response.text


def test_static_asset():
    response = client.get("/static/app.js")
    assert response.status_code == 200


def test_analyze_valid():
    response = client.post("/api/analyze", json=VALID)
    assert response.status_code == 200
    body = response.json()
    assert body == {
        "attainable_tflops": pytest.approx(4.0),
        "bottleneck": "memory",
        "compute_utilization_percent": pytest.approx(20.0),
        "ridge_point": pytest.approx(40.0),
    }


@pytest.mark.parametrize(
    "payload",
    [
        {**VALID, "memory_bandwidth_gbps": 0},
        {**VALID, "arithmetic_intensity": -1},
        {"peak_tflops": 20, "memory_bandwidth_gbps": 500},
        {**VALID, "extra": 1},
        {**VALID, "peak_tflops": "fast"},
        {**VALID, "peak_tflops": 100_001},
        {**VALID, "peak_tflops": True},
        {**VALID, "memory_bandwidth_gbps": 1e-308},
    ],
    ids=[
        "zero",
        "negative",
        "missing",
        "extra",
        "string",
        "too-large",
        "boolean",
        "tiny-bandwidth",
    ],
)
def test_analyze_rejects_invalid(payload):
    assert client.post("/api/analyze", json=payload).status_code == 422


def test_analyze_rejects_infinity_raw_body():
    raw = (
        '{"peak_tflops": Infinity, "memory_bandwidth_gbps": 500, '
        '"arithmetic_intensity": 8}'
    )
    response = client.post(
        "/api/analyze", content=raw, headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422


def test_metrics_increment_after_analysis():
    before = client.get("/metrics")
    assert before.status_code == 200
    assert "roofline_analyses_total" in before.text
    analyses_before = metric_value(before.text, "roofline_analyses_total")
    memory_before = metric_value(
        before.text, "roofline_bottleneck_total", '{bottleneck="memory"}'
    )

    assert client.post("/api/analyze", json=VALID).status_code == 200

    after = client.get("/metrics").text
    assert metric_value(after, "roofline_analyses_total") == analyses_before + 1
    assert (
        metric_value(after, "roofline_bottleneck_total", '{bottleneck="memory"}')
        == memory_before + 1
    )


def test_compute_bottleneck_label_preinitialized():
    text = client.get("/metrics").text
    assert 'roofline_bottleneck_total{bottleneck="compute"}' in text


def test_unmatched_route_label():
    client.get("/definitely-not-a-route")
    text = client.get("/metrics").text
    assert 'route="unmatched"' in text
    assert "definitely-not-a-route" not in text


def test_route_label_is_template():
    client.post("/api/analyze", json=VALID)
    text = client.get("/metrics").text
    assert re.search(
        r'http_requests_total\{method="POST",route="/api/analyze",status="200"\}',
        text,
    )
