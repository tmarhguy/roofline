#!/usr/bin/env bash
# Smoke test an *internal* Roofline Lab instance (direct to the app, not via Caddy).
# Usage: ./scripts/smoke.sh http://localhost:8000
#
# Expects /metrics to be reachable. Against the public HTTPS front door this will
# fail on purpose — Caddy returns 404 for /metrics. Use localhost / Compose
# network URLs here; use curl for public health/API checks instead.
set -euo pipefail

BASE="${1:?usage: smoke.sh <base-url>}"
BASE="${BASE%/}"

echo "Waiting for $BASE/health"
healthy=0
for _ in $(seq 1 30); do
  if curl -fsS "$BASE/health" >/dev/null 2>&1; then
    healthy=1
    break
  fi
  sleep 2
done
if [ "$healthy" -ne 1 ]; then
  echo "FAIL: $BASE/health never became healthy" >&2
  exit 1
fi

echo "Checking valid analysis"
body=$(curl -fsS -X POST "$BASE/api/analyze" \
  -H 'Content-Type: application/json' \
  -d '{"peak_tflops": 20, "memory_bandwidth_gbps": 500, "arithmetic_intensity": 8}')
python3 -c '
import json, sys
d = json.loads(sys.argv[1])
assert abs(d["attainable_tflops"] - 4) < 1e-9, d
assert d["bottleneck"] == "memory", d
' "$body"

echo "Checking invalid input is rejected with 422"
code=$(curl -s -o /dev/null -w '%{http_code}' -X POST "$BASE/api/analyze" \
  -H 'Content-Type: application/json' \
  -d '{"peak_tflops": 20, "memory_bandwidth_gbps": 0, "arithmetic_intensity": 8}')
if [ "$code" != "422" ]; then
  echo "FAIL: expected 422 for zero bandwidth, got $code" >&2
  exit 1
fi

echo "Checking /metrics"
if ! curl -fsS "$BASE/metrics" | grep -q '^roofline_analyses_total'; then
  echo "FAIL: roofline_analyses_total missing from /metrics" >&2
  exit 1
fi

echo "SMOKE OK"
