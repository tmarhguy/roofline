#!/usr/bin/env bash
# Verify the monitoring stack on the local host (Prometheus, Alertmanager, Grafana).
set -euo pipefail

PROM="${PROM_URL:-http://localhost:9090}"
AM="${ALERTMANAGER_URL:-http://localhost:9093}"
GRAFANA="${GRAFANA_URL:-http://localhost:3000}"
TIMEOUT="${VERIFY_TIMEOUT:-90}"

retry() {
  local desc="$1"; shift
  local deadline=$((SECONDS + TIMEOUT))
  until "$@" >/dev/null 2>&1; do
    if [ "$SECONDS" -ge "$deadline" ]; then
      echo "FAIL: $desc" >&2
      return 1
    fi
    sleep 3
  done
  echo "ok: $desc"
}

prom_value_is_one() {
  curl -fsS -G "$PROM/api/v1/query" --data-urlencode "query=$1" | python3 -c '
import json, sys
r = json.load(sys.stdin)["data"]["result"]
sys.exit(0 if r and r[0]["value"][1] == "1" else 1)
'
}

rules_list_app_down() {
  curl -fsS "$PROM/api/v1/rules" | grep -q '"RooflineAppDown"'
}

retry 'Prometheus up{job="roofline"} == 1' prom_value_is_one 'up{job="roofline"}'
retry 'Prometheus probe_success{job="blackbox-health"} == 1' prom_value_is_one 'probe_success{job="blackbox-health"}'
retry 'Prometheus rules include RooflineAppDown' rules_list_app_down
retry 'Alertmanager ready' curl -fsS "$AM/-/ready"
retry 'Grafana healthy' curl -fsS "$GRAFANA/api/health"
retry 'Grafana dashboard roofline-ops visible anonymously' curl -fsS "$GRAFANA/api/dashboards/uid/roofline-ops"

echo "MONITORING OK"
