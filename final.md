# CIS 1912 Final Project: GPU Roofline Lab: Agent Build Spec (v2, final)

> **Audience:** a coding agent (and its human operators) building this repo from an empty directory.
> **Deadline:** Monday, December 7, 2026, 12:00 PM ET. **Internal submit target:** Sunday Dec 6, 9:00 PM ET.
> **Feature freeze:** Sunday Dec 6, 4:00 PM ET. After that: evidence, write-up, and verification only.
> Steps marked **[HUMAN]** need a person (AWS console, GitHub settings, Discord, screenshots). The agent should prepare everything around them and print exact instructions.

---

## 0. Rules of engagement (read first)

1. **Grading is per topic:** Topic attempted (1) + Correct/working implementation (2) + Explanation & justification (2) = **5 per topic**. A topic that is *partially* working scores 1/2 on implementation. A partly working topic costs points, so **only claim a topic in WRITEUP.md if every acceptance check in this spec passes.** If it doesn't pass, list it under "Additional practices (not claimed)" or delete it.
2. **Hard requirements from the spec (non-negotiable):**
   - ≥ 4 distinct topics, each one a tool or practice *we configure ourselves* that solves a specific DevOps problem and has an alternative.
   - All three pillars covered: **Reproducibility, Portability, Observability**.
   - Hosted on **AWS** and accessible to graders.
   - **Write-up:** for each topic, a short paragraph giving (a) the pillar(s) it supports and (b) what we'd have to do without it and what problems that causes. We also name the **alternative tool** we could have picked and why we didn't, because the spec defines a topic as having one.
3. **The app is a hackathon-sized prop.** Once the Phase 1 acceptance checks pass, add no more app features.
4. **No Kubernetes, Terraform, ECS, load balancers, databases, auth, or frontend frameworks.** Every addition beyond the core must fit inside its timebox.
5. **Pin everything.** Python deps use exact `==` versions. Docker images use a specific version tag (look up the current stable tag at build time). **Never use `latest`.** GitHub Actions use current major versions.
6. **Commit after every phase** with a descriptive message. The git history is itself evidence.

---

## 1. Topic plan (tiers)

| Tier | # | Official topic (spec wording) | Our implementation | Pillars | Timebox |
|---|---|---|---|---|---|
| **Core** | 1 | Dockerfile | Python 3.12-slim image, non-root, HEALTHCHECK | Reproducibility, Portability | 30 min |
| **Core** | 2 | Docker Compose for local development | app + Prometheus + Grafana + Blackbox + Alertmanager; dev override with hot reload | Reproducibility, Portability | 45 min |
| **Core** | 3 | CI/CD pipeline (GitHub Actions) | lint → test → config checks → image build → full-stack integration smoke | Reproducibility, Portability | 45 min |
| **Core** | 4 | Automated tests in CI | Pytest unit + API tests, coverage gate ≥ 90%, plus `promtool` alert-rule tests | Reproducibility | 30 min |
| **Core** | 5 | Metrics (Prometheus) | Custom counters/histogram, 15 s scrape | Observability | 40 min |
| **Core** | 6 | Dashboards (Grafana) | Provisioned-as-code datasource and dashboard, public read-only view | Observability | 40 min |
| **Cushion** | 7 | One-command setup (Makefile) | `make up`, `make dev`, `make test`, `make check`, `make traffic`, … | Reproducibility, Portability | 20 min |
| **Cushion** | 8 | Pre-commit hooks | ruff, YAML/JSON checks, private-key detection; same hooks enforced in CI | Reproducibility | 20 min |
| **Cushion** | 9 | Uptime / health check monitoring | Blackbox exporter probing `/health`, plus Docker HEALTHCHECK | Observability | 25 min |
| **Cushion** | 10 | Alerting | Prometheus alert rules → Alertmanager → Discord webhook | Observability | 40 min |
| **Stretch** | 11 | TLS certificates | Caddy reverse proxy, automatic Let's Encrypt, blocks public `/metrics` | Reproducibility (+ security) | 45 min, needs domain |
| **Stretch** | 12 | Automated rollbacks (+ makes #3 true CD) | Pull-based deploy script on EC2 with health-gated rollback | Reproducibility, Observability | 60 min |

**Order of work:** Core (all six) → AWS deploy of Core → Cushion → redeploy → Stretch only if ahead of schedule. **Never start Stretch before the Core and Cushion tiers are deployed and verified on AWS.**

**Pillar coverage check:** Reproducibility (1, 2, 3, 4, 7, 8, 11, 12), Portability (1, 2, 3, 7), Observability (5, 6, 9, 10, 12). The core tier alone already covers all three.

---

## 2. Application spec

### 2.1 Model (`app/roofline.py`)

All units: compute in **TFLOPS**, bandwidth in **GB/s**, intensity in **FLOP/byte**.

```
memory_roof_tflops  = bandwidth_gbps * intensity / 1000
attainable_tflops   = min(peak_tflops, memory_roof_tflops)
ridge_point         = 1000 * peak_tflops / bandwidth_gbps          # FLOP/byte
utilization_percent = attainable_tflops / peak_tflops * 100
bottleneck          = "memory" if memory_roof_tflops < peak_tflops and not isclose(memory_roof_tflops, peak_tflops, rel_tol=1e-9)
                      else "compute"                              # at the ridge point → "compute"
```

- Pure function `analyze(peak_tflops, memory_bandwidth_gbps, arithmetic_intensity) -> dict`.
- Raise `ValueError` for any input that is ≤ 0, NaN, or ±inf (`math.isfinite`). The API layer also validates, but the model must defend itself so the unit tests can test it directly.

### 2.2 API (`app/main.py`, FastAPI)

| Method & path | Behavior |
|---|---|
| `GET /` | Serves `app/static/index.html` (resolve the path with `Path(__file__).parent / "static"`) |
| `GET /static/*` | `StaticFiles` mount |
| `POST /api/analyze` | Validates, calls `analyze`, increments metrics, returns JSON |
| `GET /health` | `{"status": "ok"}`, 200 |
| `GET /metrics` | `prometheus_client.generate_latest()`, content type `CONTENT_TYPE_LATEST` |

Request model (Pydantic v2):

```python
class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    peak_tflops: float = Field(gt=0, le=100_000, allow_inf_nan=False)
    memory_bandwidth_gbps: float = Field(gt=0, le=1_000_000, allow_inf_nan=False)
    arithmetic_intensity: float = Field(gt=0, le=1_000_000, allow_inf_nan=False)
```

Invalid input returns **422** (FastAPI default). The example below must be exact:

```json
POST /api/analyze  {"peak_tflops": 20, "memory_bandwidth_gbps": 500, "arithmetic_intensity": 8}
→ 200 {"attainable_tflops": 4.0, "bottleneck": "memory", "compute_utilization_percent": 20.0, "ridge_point": 40.0}
```

### 2.3 Metrics (exact names: the dashboard and alerts depend on them)

| Python object | Exposed series | Labels |
|---|---|---|
| `Counter("http_requests", ...)` | `http_requests_total` | `method`, `route`, `status` |
| `Histogram("http_request_duration_seconds", ...)` | `http_request_duration_seconds_bucket/_sum/_count` | `method`, `route` |
| `Counter("roofline_analyses", ...)` | `roofline_analyses_total` | none (successful analyses only) |
| `Counter("roofline_bottleneck", ...)` | `roofline_bottleneck_total` | `bottleneck` ∈ {`memory`, `compute`} |

- Record HTTP metrics in a middleware. The **`route` label must be the route template** (`request.scope.get("route").path`), or the literal `"unmatched"` if there is no route. This stops internet scanners hitting random paths from blowing up label cardinality on the public instance.
- Pre-initialize both `bottleneck` label values with `.labels(...)` so they show as 0 before first use.

### 2.4 Frontend (`app/static/`: vanilla HTML/CSS/JS, no CDN)

- Three number inputs, prefilled with 20 / 500 / 8, and an "Analyze" button. The button POSTs to `/api/analyze`.
- Result cards: attainable TFLOPS, bottleneck, utilization %, ridge point.
- A log-log roofline chart drawn as inline SVG in JS: the blue roofline, plus a green marker for the workload. Show readable error text on 422.
- One page and no build step. When it works, stop.

---

## 3. Repository layout (final)

```
gpu-roofline-lab/
├── app/
│   ├── __init__.py
│   ├── main.py                 # API, middleware, metrics
│   ├── roofline.py             # model
│   └── static/{index.html, style.css, app.js}
├── tests/
│   ├── test_roofline.py
│   └── test_api.py
├── monitoring/
│   ├── prometheus/
│   │   ├── prometheus.yml
│   │   ├── alerts.yml
│   │   └── alerts.test.yml     # promtool unit tests for alert rules
│   ├── alertmanager/alertmanager.yml
│   ├── blackbox/blackbox.yml
│   └── grafana/
│       ├── provisioning/
│       │   ├── datasources/prometheus.yml
│       │   └── dashboards/provider.yml
│       └── dashboards/roofline-ops.json
├── deploy/
│   ├── Caddyfile               # Stretch #11 only
│   └── ec2-bootstrap.sh
├── scripts/
│   ├── smoke.sh
│   ├── verify-monitoring.sh
│   ├── traffic.py
│   └── deploy.sh               # Stretch #12 only
├── docs/evidence/              # screenshots (PNG) referenced by WRITEUP.md
├── .github/workflows/ci.yml
├── .pre-commit-config.yaml
├── Dockerfile
├── compose.yaml
├── compose.dev.yaml
├── Makefile
├── requirements.txt            # runtime, exact pins
├── requirements-dev.txt        # -r requirements.txt + pytest, pytest-cov, httpx, pre-commit, ruff
├── pyproject.toml              # ruff + pytest config
├── .env.example
├── .dockerignore
├── .gitignore                  # .env, secrets/, __pycache__/, .venv/, deploy.log, .deploy-failed, .coverage
├── README.md                   # how to run
└── WRITEUP.md                  # graded deliverable
```

---

## 4. Build phases (each ends with acceptance checks; commit after each)

### Phase 0: AWS access **[HUMAN]**, do this FIRST (Sat, ~20 min)
Launching the instance now lets account problems surface while there's still time to fix them.
- **Ubuntu 24.04 LTS** AMI, **t3.small** (Grafana + Prometheus are tight on 1 GB), 20 GB gp3.
- Allocate and associate an **Elastic IP** so the URL in the write-up never changes.
- Security group inbound: **22 from My IP only**, **80 from 0.0.0.0/0**, **3000 from 0.0.0.0/0** (read-only Grafana for graders), **443 from 0.0.0.0/0** only if doing Stretch #11. Leave 9090, 9093, and 9115 closed.
- SSH in, then run `deploy/ec2-bootstrap.sh` once it exists (Phase 8). Until then, just confirm you can SSH in.
- If the course account is a time-limited lab environment where instances stop when the session ends, find out now. The URL has to be live while grading happens. Ask on Ed if unsure.
- ✅ Done when: `ssh ubuntu@<EIP>` works.

### Phase 1: App + model
Implement §2. Create a venv locally and run `uvicorn app.main:app --reload`.
- ✅ `curl localhost:8000/health` → `{"status":"ok"}`
- ✅ The example request returns exactly the response in §2.2
- ✅ The browser page renders the chart and results

### Phase 2: Tests (Topic 4)
`tests/test_roofline.py` (parametrized):

| peak | bw | I | expect |
|---|---|---|---|
| 20 | 500 | 8 | 4.0 TFLOPS, memory, 20%, ridge 40 |
| 20 | 500 | 100 | 20.0 TFLOPS, compute, 100% |
| 20 | 500 | 40 | 20.0 TFLOPS, compute (ridge point), 100% |
| 20 | 0 | 8 | ValueError |
| 20 | 500 | -1 | ValueError |
| 0 | 500 | 8 | ValueError |
| inf / nan in any field | | | ValueError |

`tests/test_api.py` (FastAPI `TestClient`):
- `/health` returns 200 and the JSON body; `/` returns 200 with `text/html`.
- A valid analyze request returns 200 with the expected body (use `pytest.approx`).
- 422 for: a zero field, a negative field, a missing field, an extra field, a string value, and `Infinity` sent as a raw body (`content='{"peak_tflops": Infinity, ...}'`).
- `/metrics` contains `roofline_analyses_total`, and the value **increases by 1** after one successful analysis. It increases `roofline_bottleneck_total{bottleneck="memory"}` too.
- `pyproject.toml`: `[tool.pytest.ini_options] addopts = "-v"`.
- ✅ `pytest --cov=app --cov-fail-under=90` passes.
- ✅ **Mutation check:** temporarily change `/ 1000` to `/ 100` in `roofline.py` and confirm tests fail. Revert. Note this in the write-up.

### Phase 3: Dockerfile (Topic 1)

```dockerfile
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app/ ./app/
RUN useradd --create-home --uid 10001 appuser
USER appuser
EXPOSE 8000
# slim image has no curl → use Python for the health check
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health', timeout=2).status == 200 else 1)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

`.dockerignore`: `.git`, `.github`, `tests`, `docs`, `monitoring`, `deploy`, `scripts`, `.venv`, `__pycache__`, `*.pyc`, `.env`, `secrets`, `.coverage`.
- ✅ `docker build -t roofline-lab .` succeeds
- ✅ `docker run --rm -p 8000:8000 roofline-lab` → `/health` OK, and `docker ps` shows `(healthy)` after about 15 s
- ✅ `docker run --rm roofline-lab whoami` → `appuser`

### Phase 4: Compose (Topic 2) + monitoring configs (Topics 5, 6, 9, 10)

**`.env.example`** (copied to `.env` by `make setup`; `.env` is gitignored):
```
APP_BIND=0.0.0.0
APP_PORT=8000
GRAFANA_ADMIN_PASSWORD=change-me
DOMAIN=localhost
# COMPOSE_PROFILES=tls    # Stretch #11 only
```

**`compose.yaml`** (replace every `<pin>` with a current stable version tag):
```yaml
name: roofline-lab

services:
  app:
    build: .
    image: roofline-lab:local
    ports:
      - "${APP_BIND:-0.0.0.0}:${APP_PORT:-8000}:8000"
    restart: unless-stopped
    # healthcheck inherited from Dockerfile HEALTHCHECK

  prometheus:
    image: prom/prometheus:<pin>
    command:
      - --config.file=/etc/prometheus/prometheus.yml
      - --storage.tsdb.path=/prometheus
      - --storage.tsdb.retention.time=15d
    volumes:
      - ./monitoring/prometheus:/etc/prometheus:ro
      - prometheus-data:/prometheus
    ports:
      - "127.0.0.1:9090:9090"     # private; reach via SSH tunnel
    depends_on:
      app:
        condition: service_healthy
    restart: unless-stopped

  blackbox:
    image: prom/blackbox-exporter:<pin>
    volumes:
      - ./monitoring/blackbox/blackbox.yml:/etc/blackbox_exporter/config.yml:ro
    restart: unless-stopped

  alertmanager:
    image: prom/alertmanager:<pin>
    volumes:
      - ./monitoring/alertmanager:/etc/alertmanager:ro
      - alertmanager-data:/alertmanager
    secrets:
      - discord_webhook_url
    ports:
      - "127.0.0.1:9093:9093"
    restart: unless-stopped

  grafana:
    image: grafana/grafana:<pin>
    environment:
      GF_SECURITY_ADMIN_USER: admin
      GF_SECURITY_ADMIN_PASSWORD: ${GRAFANA_ADMIN_PASSWORD:?set GRAFANA_ADMIN_PASSWORD in .env}
      GF_USERS_ALLOW_SIGN_UP: "false"
      GF_AUTH_ANONYMOUS_ENABLED: "true"        # graders can view without credentials
      GF_AUTH_ANONYMOUS_ORG_ROLE: Viewer        # read-only
      GF_DASHBOARDS_DEFAULT_HOME_DASHBOARD_PATH: /etc/grafana/dashboards/roofline-ops.json
    volumes:
      - ./monitoring/grafana/provisioning:/etc/grafana/provisioning:ro
      - ./monitoring/grafana/dashboards:/etc/grafana/dashboards:ro
      - grafana-data:/var/lib/grafana
    ports:
      - "3000:3000"
    depends_on:
      - prometheus
    restart: unless-stopped

  caddy:                       # Stretch #11 only; inactive unless COMPOSE_PROFILES=tls
    image: caddy:<pin>
    profiles: ["tls"]
    environment:
      DOMAIN: ${DOMAIN:-localhost}
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./deploy/Caddyfile:/etc/caddy/Caddyfile:ro
      - caddy-data:/data
      - caddy-config:/config
    depends_on:
      - app
    restart: unless-stopped

secrets:
  discord_webhook_url:
    file: ./secrets/discord_webhook_url

volumes:
  prometheus-data:
  alertmanager-data:
  grafana-data:
  caddy-data:
  caddy-config:
```

**`compose.dev.yaml`** (this is the "for local development" part of the spec's wording):
```yaml
services:
  app:
    command: ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
    volumes:
      - ./app:/app/app
```

**`monitoring/prometheus/prometheus.yml`**
```yaml
global:
  scrape_interval: 15s
  evaluation_interval: 15s

rule_files:
  - /etc/prometheus/alerts.yml

alerting:
  alertmanagers:
    - static_configs:
        - targets: ["alertmanager:9093"]

scrape_configs:
  - job_name: roofline
    metrics_path: /metrics
    static_configs:
      - targets: ["app:8000"]

  - job_name: blackbox-health
    metrics_path: /probe
    params:
      module: [http_2xx]
    static_configs:
      - targets: ["http://app:8000/health"]
    relabel_configs:
      - source_labels: [__address__]
        target_label: __param_target
      - source_labels: [__param_target]
        target_label: instance
      - target_label: __address__
        replacement: blackbox:9115

  - job_name: prometheus
    static_configs:
      - targets: ["localhost:9090"]
```

**`monitoring/blackbox/blackbox.yml`**
```yaml
modules:
  http_2xx:
    prober: http
    timeout: 5s
    http:
      method: GET
      valid_status_codes: [200]
```

**`monitoring/prometheus/alerts.yml`**
```yaml
groups:
  - name: roofline-lab
    rules:
      - alert: RooflineAppDown
        expr: up{job="roofline"} == 0
        for: 1m
        labels:
          severity: critical
        annotations:
          summary: "Roofline app is not being scraped"
      - alert: RooflineHealthProbeFailing
        expr: probe_success{job="blackbox-health"} == 0
        for: 1m
        labels:
          severity: critical
        annotations:
          summary: "Roofline /health probe is failing"
      - alert: RooflineHighP95Latency
        expr: histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket[5m]))) > 0.5
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "Roofline p95 latency above 500 ms"
```

**`monitoring/prometheus/alerts.test.yml`** (run with `promtool test rules`)
```yaml
rule_files:
  - alerts.yml
evaluation_interval: 1m
tests:
  - interval: 1m
    input_series:
      - series: 'up{job="roofline", instance="app:8000"}'
        values: '1 1 0 0 0 0'
    alert_rule_test:
      - eval_time: 2m
        alertname: RooflineAppDown
        exp_alerts: []
      - eval_time: 4m
        alertname: RooflineAppDown
        exp_alerts:
          - exp_labels:
              severity: critical
              job: roofline
              instance: app:8000
            exp_annotations:
              summary: "Roofline app is not being scraped"
```

**`monitoring/alertmanager/alertmanager.yml`**
```yaml
route:
  receiver: discord
  group_by: [alertname]
  group_wait: 30s
  group_interval: 5m
  repeat_interval: 4h
receivers:
  - name: discord
    discord_configs:
      - webhook_url_file: /run/secrets/discord_webhook_url
        send_resolved: true
```
> Agent: check that `discord_configs.webhook_url_file` is supported by the pinned Alertmanager version (see the Alertmanager configuration docs). If it isn't, use `webhook_configs` with `url_file` and a Discord-compatible URL, or pin a newer Alertmanager. `make setup` creates `secrets/discord_webhook_url` with a placeholder. **[HUMAN]** pastes the real Discord webhook URL into that file on EC2 (Discord: Server Settings → Integrations → Webhooks → New Webhook → Copy URL). The file must be readable by the container user (`chmod 644`; it lives in a gitignored directory on a single-user host). Write down this trade-off.

**Grafana provisioning**

`monitoring/grafana/provisioning/datasources/prometheus.yml`
```yaml
apiVersion: 1
datasources:
  - name: Prometheus
    uid: prometheus
    type: prometheus
    access: proxy
    url: http://prometheus:9090
    isDefault: true
    editable: false
```

`monitoring/grafana/provisioning/dashboards/provider.yml`
```yaml
apiVersion: 1
providers:
  - name: roofline
    folder: Roofline Lab
    type: file
    disableDeletion: true
    allowUiUpdates: false
    options:
      path: /etc/grafana/dashboards
```

`monitoring/grafana/dashboards/roofline-ops.json`: dashboard `uid: "roofline-ops"`, title **"Roofline Lab: Operations"**, refresh 10s, default range last 1h. Every panel uses datasource `{"type": "prometheus", "uid": "prometheus"}`. Panels:

| Panel | Type | Query |
|---|---|---|
| App scrape status | stat (value mappings 1→UP green, 0→DOWN red) | `up{job="roofline"}` |
| Health probe | stat (1→PASS, 0→FAIL) | `probe_success{job="blackbox-health"}` |
| Total analyses | stat | `sum(roofline_analyses_total)` |
| Request rate by route | timeseries | `sum by (route) (rate(http_requests_total[1m]))` |
| P95 latency (s) | timeseries | `histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket[5m])))` |
| Rejected inputs (422/min) | timeseries | `sum(rate(http_requests_total{route="/api/analyze",status="422"}[1m])) * 60` |
| Bottleneck distribution | piechart | `sum by (bottleneck) (roofline_bottleneck_total)` |

Acceptance (local):
- ✅ `make up` from a fresh clone → `docker compose ps` shows every service running, with app `(healthy)`
- ✅ Prometheus `/targets` (localhost:9090) lists `roofline`, `blackbox-health`, and `prometheus` as all **UP**
- ✅ `docker compose down && docker compose up -d` (and also `docker compose rm -sf grafana && docker compose up -d grafana`) → the dashboard comes back automatically with **no manual clicks**
- ✅ `make traffic` moves the numbers on every panel
- ✅ `docker compose stop app` → within about 2 min, Prometheus `/alerts` shows `RooflineAppDown` FIRING and a Discord message arrives. `docker compose start app` → a resolved message arrives.
- ✅ `make dev` → editing `app/main.py` reloads the server without a rebuild

### Phase 5: Makefile (Topic 7)

Targets (use tabs; `.PHONY` all):
```
help          list targets (default goal)
setup         create .env from .env.example and secrets/discord_webhook_url placeholder if missing (idempotent)
install       python venv + pip install -r requirements-dev.txt + pre-commit install
up            setup, then docker compose up -d --build --wait
dev           setup, then docker compose -f compose.yaml -f compose.dev.yaml up --build
down          docker compose down
logs          docker compose logs -f --tail=100
test          pytest --cov=app --cov-fail-under=90
lint          pre-commit run --all-files
check         setup; docker compose config --quiet;
              docker compose run --rm --no-deps --entrypoint promtool prometheus check config /etc/prometheus/prometheus.yml;
              docker compose run --rm --no-deps --entrypoint promtool prometheus test rules /etc/prometheus/alerts.test.yml;
              docker compose run --rm --no-deps --entrypoint amtool alertmanager check-config /etc/alertmanager/alertmanager.yml
smoke         ./scripts/smoke.sh http://localhost:$(APP_PORT)
verify        ./scripts/verify-monitoring.sh
traffic       python scripts/traffic.py --url $(URL) --seconds 120   (URL defaults to http://localhost:8000)
tunnel        print: ssh -L 9090:localhost:9090 -L 9093:localhost:9093 ubuntu@$(HOST)
clean         docker compose down -v
```
`make check` reuses the image tags and mounts from compose, so tool versions are pinned in exactly one place.
- ✅ A fresh clone + `make up` gives the whole stack running; `make check` passes.

### Phase 6: Pre-commit (Topic 8)

`.pre-commit-config.yaml` (pin `rev`s to current releases):
- `pre-commit/pre-commit-hooks`: `trailing-whitespace`, `end-of-file-fixer`, `check-yaml`, `check-json`, `check-added-large-files`, `detect-private-key`, `check-merge-conflict`
- `astral-sh/ruff-pre-commit`: `ruff` (with `--fix`) and `ruff-format`
- ✅ `pre-commit run --all-files` is clean
- ✅ **Demo:** stage a file containing a fake `-----BEGIN RSA PRIVATE KEY-----` header and confirm the commit is blocked. Screenshot it, then delete the file.

### Phase 7: GitHub Actions (Topics 3 and 4)

`scripts/smoke.sh` (bash, `set -euo pipefail`, takes the base URL as `$1`):
1. Poll `/health` up to 30× at 2 s intervals; exit 1 if it never comes up (use `if`, not `&&`, for the check).
2. POST the example request and assert `attainable_tflops == 4` and `bottleneck == "memory"`, parsing with `python3 -c` (no jq dependency).
3. POST with bandwidth 0 and assert HTTP 422.
4. GET `/metrics` and assert it contains `roofline_analyses_total`.
5. Print `SMOKE OK`.

`scripts/verify-monitoring.sh` (retry each check for up to 90 s):
1. Prometheus `GET localhost:9090/api/v1/query?query=up{job="roofline"}` → value `"1"`.
2. Prometheus `probe_success{job="blackbox-health"}` → `"1"`.
3. Prometheus `GET /api/v1/rules` lists `RooflineAppDown`.
4. Alertmanager `GET localhost:9093/-/ready` → 200.
5. Grafana `GET localhost:3000/api/health` → 200, and `GET localhost:3000/api/dashboards/uid/roofline-ops` → 200 (anonymous Viewer).
6. Print `MONITORING OK`.

`.github/workflows/ci.yml`:
```yaml
name: CI
on:
  push:
    branches: [main]
  pull_request:
  workflow_dispatch:

concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: true

env:
  GRAFANA_ADMIN_PASSWORD: ci-only-not-a-secret

jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - uses: pre-commit/action@v3.0.1

  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12", cache: pip }
      - run: pip install -r requirements-dev.txt
      - run: pytest --cov=app --cov-report=term-missing --cov-fail-under=90

  config-check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: make check

  integration:
    needs: [lint, test, config-check]
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: make setup
      - name: Build image
        run: docker build -t roofline-lab:ci .
      - name: Standalone container smoke test
        run: |
          docker run -d --name smoke -p 8000:8000 roofline-lab:ci
          ./scripts/smoke.sh http://localhost:8000
          docker rm -f smoke
      - name: Full stack up
        run: docker compose up -d --build --wait --wait-timeout 180
      - run: ./scripts/smoke.sh http://localhost:8000
      - run: ./scripts/verify-monitoring.sh
      - if: failure()
        run: docker compose logs --no-color
      - if: always()
        run: docker compose down -v
```
(Agent: bump action major versions if newer ones exist.)

**[HUMAN]** GitHub → Settings → Branches → protect `main`: require PRs and require all four CI checks to pass.
- ✅ A green run on `main`; screenshot the job graph
- ✅ **Failure demo:** open a PR from branch `demo/broken-test` that changes `/ 1000` → `/ 100`. CI goes red at `test`, and `integration` is skipped. Screenshot it, then close the PR without merging. **This evidence is worth implementation points for both Topic 3 and Topic 4.**

### Phase 8: AWS deployment (Sun morning)

`deploy/ec2-bootstrap.sh` (idempotent, Ubuntu 24.04):
```bash
#!/usr/bin/env bash
set -euo pipefail
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sudo sh   # installs engine + compose plugin + buildx
fi
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"
echo "Log out and back in, then: git clone <repo> roofline && cd roofline && make setup"
```

On the instance **[HUMAN]**:
```bash
git clone https://github.com/<org>/gpu-roofline-lab.git roofline && cd roofline
make setup
# edit .env: APP_PORT=80, a strong GRAFANA_ADMIN_PASSWORD
# paste the Discord webhook into secrets/discord_webhook_url
make up
```
- ✅ From a **different network** (phone on cellular): `http://<EIP>/` works and an analysis runs
- ✅ `http://<EIP>:3000` shows the dashboard read-only without login, and admin needs the password
- ✅ `http://<EIP>:9090` is **not** reachable from outside (that's expected)
- ✅ `sudo reboot` → the stack comes back by itself (Docker is enabled at boot, plus `restart: unless-stopped`)
- ✅ `make traffic URL=http://<EIP>` → live panels move
- ✅ Leave the instance **running until grades are released**

### Phase 9: Cushion verification on AWS
- ✅ `docker compose stop app` on EC2 → Discord alert within about 2 min; `start` → resolved. Screenshot both, plus Prometheus `/alerts` through the SSH tunnel.

### Phase 10 (Stretch #11): TLS with Caddy (timebox 45 min; skip if no domain)
- **[HUMAN]** Create a DNS A record such as `roofline.<your-domain>` (e.g. a tmarhguy.com subdomain) pointing to the EIP, and open port 443. Fallback with no DNS: `<EIP-with-dashes>.sslip.io`.
- `deploy/Caddyfile`:
  ```
  {$DOMAIN} {
  	encode zstd gzip
  	@metrics path /metrics
  	respond @metrics "Not found" 404
  	reverse_proxy app:8000
  }
  ```
- On EC2 `.env`: `DOMAIN=roofline.<domain>`, `COMPOSE_PROFILES=tls`, `APP_BIND=127.0.0.1`, `APP_PORT=8000`. Then `make up`.
- ✅ `https://roofline.<domain>` has a valid certificate; `http://` redirects to HTTPS; public `/metrics` → 404; Prometheus still scrapes `app:8000` internally (target UP).
- If it's not green within the timebox, revert `.env` to Phase 8 values and **don't claim it**.

### Phase 11 (Stretch #12): Pull-based CD + automated rollback (timebox 60 min)
`scripts/deploy.sh`, run on EC2 by cron every 5 min (`*/5 * * * * cd ~/roofline && ./scripts/deploy.sh >> deploy.log 2>&1`):
```bash
#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
exec 9>/tmp/roofline-deploy.lock; flock -n 9 || exit 0
set -a; . ./.env; set +a
REF="${DEPLOY_REF:-origin/main}"
git fetch --quiet origin
CURRENT=$(git rev-parse HEAD)
TARGET=$(git rev-parse "$REF")
[ "$CURRENT" = "$TARGET" ] && exit 0
if [ -f .deploy-failed ] && [ "$(cat .deploy-failed)" = "$TARGET" ]; then exit 0; fi
log() { echo "$(date -Is) $*"; }
log "deploying $TARGET (current $CURRENT)"
git checkout --quiet --detach "$TARGET"
if docker compose up -d --build --wait --wait-timeout 120 && ./scripts/smoke.sh "http://localhost:${APP_PORT}"; then
  log "deploy OK"; rm -f .deploy-failed
else
  log "deploy FAILED: rolling back to $CURRENT"
  echo "$TARGET" > .deploy-failed
  git checkout --quiet --detach "$CURRENT"
  docker compose up -d --build --wait --wait-timeout 120
  ./scripts/smoke.sh "http://localhost:${APP_PORT}" && log "rollback OK"
  exit 1
fi
```
- Main is protected and CI-gated (Phase 7), so only CI-passing commits reach `origin/main`. This makes the pipeline genuine CI/CD **without opening SSH to GitHub runners** (pull-based).
- ✅ Merge a trivial PR (e.g. change page footer text) → live within 5 min, visible in `deploy.log`
- ✅ **Rollback demo:** push branch `demo/broken-health` where `/health` returns 500, then run `DEPLOY_REF=origin/demo/broken-health ./scripts/deploy.sh` → the log shows FAILED and then rollback OK, and the site stays up. Screenshot `deploy.log` and the Grafana health panel.
- If it's not green within the timebox, remove the cron entry and **don't claim it**. CI remains the claimed Topic 3 (call it "CI pipeline", not CI/CD).

---

## 5. Evidence checklist (`docs/evidence/`, linked from WRITEUP.md)

| File | Shows | Topic |
|---|---|---|
| `01-docker-build.png` | `docker build` success + `docker ps` (healthy) + `whoami` → appuser | 1 |
| `02-compose-ps.png` | All services up with app healthy, from one command | 2, 7 |
| `03-dev-reload.png` | Hot reload in `make dev` | 2 |
| `04-pytest.png` | Tests passing with coverage ≥ 90% | 4 |
| `05-ci-green.png` | Green CI job graph on main | 3 |
| `06-ci-red.png` | Broken-test PR blocked; integration skipped | 3, 4 |
| `07-prom-targets.png` | Targets UP (via SSH tunnel on EC2) | 5, 9 |
| `08-grafana.png` | Dashboard with live data from EC2 | 6 |
| `09-alert-firing.png` + `10-discord.png` | Alert FIRING plus Discord firing/resolved messages | 10 |
| `11-precommit-block.png` | Commit blocked by `detect-private-key` | 8 |
| `12-live-app-phone.png` | App used from an external network | Deploy |
| `13-tls.png` | Valid cert padlock; `/metrics` 404 | 11 (stretch) |
| `14-rollback-log.png` | `deploy.log` showing failed deploy then rollback | 12 (stretch) |

---

## 6. WRITEUP.md template (graded: fill it in only after the topic passes)

```markdown
# GPU Roofline Lab: CIS 1912 Final Project
**Team:** … · **Repo:** <url> · **Live app:** http://<EIP>/ (or https://roofline.<domain>) · **Dashboard (read-only):** http://<EIP>:3000

## Project Overview          (3–4 sentences: what the app computes; hackathon-sized by design; the focus is DevOps)
## Live AWS Deployment       (EC2 t3.small, Ubuntu 24.04, Elastic IP, security-group rules and why each port is open/closed)
## System Architecture       (ASCII diagram: browser → app:80; Prometheus scrapes app + blackbox; rules → Alertmanager → Discord; Grafana → Prometheus)
## Pillar Coverage Matrix    (table: topic × Reproducibility / Portability / Observability, using the words, not ticks)

## DevOps Topics
### 1. Dockerfile
### 2. Docker Compose for Local Development
### 3. CI Pipeline (GitHub Actions)        ← rename to "CI/CD Pipeline" only if Stretch #12 passed
### 4. Automated Tests in CI
### 5. Metrics (Prometheus)
### 6. Dashboards (Grafana)
### 7. One-Command Setup (Makefile)
### 8. Pre-commit Hooks
### 9. Uptime / Health Check Monitoring
### 10. Alerting
### 11. TLS Certificates                   ← only if passed
### 12. Automated Rollbacks                ← only if passed

## Reproduction Instructions (git clone → make up → open localhost:8000 / :3000)
## Implementation Evidence  (embedded screenshots from docs/evidence)
## Limitations              (single instance, no HA; blackbox probes from inside the host, so it is not a true external vantage point; anonymous Grafana viewer is intentional; app metrics endpoint is public unless TLS/Caddy is enabled; no real GPU)
```

**Each topic section must contain these five labelled parts in one short paragraph (~120–180 words):**
1. **What we implemented**: the concrete files (e.g. `Dockerfile`, `compose.yaml`).
2. **How it works / decisions**: two or three specific decisions and *why* (e.g. non-root user, slim base, Python healthcheck because the slim image has no curl).
3. **Pillar(s)**: named explicitly, with one clause saying how.
4. **Without it**: the manual process and the concrete problems it causes.
5. **Alternative tool** and why we didn't pick it.

Talking points per topic:

| Topic | Pillars | Without it → problems | Alternative tool (why not) |
|---|---|---|---|
| Dockerfile | Repro, Port | Hand-install Python/deps per machine → version drift, "works on my machine", undocumented setup | Buildpacks / Podman / Nix (Buildpacks hide config; Nix too steep for the timeline; Podman is equivalent but Docker is what EC2 and CI support out of the box) |
| Compose | Repro, Port | Five `docker run`s with hand-made networks, volumes, ordering → error-prone, undocumented | Kubernetes (kind/minikube) (orchestration overhead unjustified for one host) |
| GitHub Actions | Repro, Port | Manually run tests and builds before each merge → skipped steps, regressions reach main | GitLab CI / Jenkins (repo already on GitHub; Jenkins needs a server to operate) |
| Automated tests | Repro | Manually click through the UI → inconsistent, misses edge cases like inf/NaN and the ridge point | unittest / manual QA (pytest is less boilerplate and has fixtures and parametrize) |
| Prometheus | Obs | SSH in and grep logs → no history, no rates or percentiles | CloudWatch / Datadog (cost and vendor lock-in; pull model fits a self-hosted stack) |
| Grafana | Obs | Ad-hoc PromQL in the Prometheus UI → not shareable, not at-a-glance; clicked-together dashboards are lost on rebuild | CloudWatch dashboards / Prometheus UI (no provisioning-as-code for our stack; weak visuals) |
| Makefile | Repro, Port | README full of copy-paste commands → typos, missed steps, onboarding friction | just / Task (an extra install; make ships everywhere) |
| Pre-commit | Repro | Rely on reviewers to catch formatting issues and leaked keys → inconsistent, a leaked key is permanent in git history | husky / lefthook (Node-centric / an extra binary; pre-commit is Python-native) |
| Blackbox health checks | Obs | Notice outages when someone complains | UptimeRobot / Route 53 health checks (external SaaS; kept the stack self-contained, but noted as a limitation) |
| Alerting | Obs | Someone has to watch dashboards 24/7 | Grafana alerting / CloudWatch alarms + SNS (alert rules as code alongside the metrics; unit-testable with promtool) |
| TLS (Caddy) | Repro (+ security) | Run certbot by hand and remember renewals → expired certs, plaintext traffic | nginx + certbot / ACM + ALB (more moving parts; ALB costs money) |
| Rollbacks | Repro, Obs | SSH in and hand-revert a bad deploy at 2 a.m. | Blue/green with ALB / ECS circuit breaker / Argo Rollouts (needs infrastructure we deliberately avoided) |

**Example paragraph (Dockerfile) at the target standard:**
> **What:** `Dockerfile` builds the app on `python:3.12-slim` with exact-pinned dependencies from `requirements.txt`, runs as a non-root `appuser`, and declares a `HEALTHCHECK` that calls `/health` with Python's `urllib`, because the slim image ships no curl. **Pillars:** *Reproducibility*: the runtime, dependency versions and start command are version-controlled, so every build produces the same environment. *Portability*: the identical image runs on our laptops, in the GitHub Actions runner, and on EC2. **Without it:** each machine would need Python and every dependency installed by hand, so versions drift between developers and the server, and a bug that appears only in production is hard to reproduce. **Alternative:** Cloud Native Buildpacks could produce an image with no Dockerfile, but they hide the build decisions we wanted to make explicit (base image, user, health check), so we chose a hand-written Dockerfile.

---

## 7. Schedule (from Sat Dec 5, 4 PM ET)

| When | Work | Exit criterion |
|---|---|---|
| Sat 4:00–4:30 | Phase 0 **[HUMAN]** AWS launch; repo init | SSH works |
| Sat 4:30–6:30 | Phases 1–3 (app, tests, Dockerfile) | Container healthy, tests green |
| Sat 6:30–8:30 | Phase 4 (Compose + full monitoring stack) | Dashboard auto-loads; alert fires locally |
| Sat 8:30–10:00 | Phases 5–7 (Makefile, pre-commit, CI) | Green CI + red-PR demo |
| Sun 9:00–11:00 | Phase 8–9 (AWS deploy + verify) | External access + Discord alert from EC2 |
| Sun 11:00–4:00 | Stretch #11 then #12, each strictly timeboxed | Passes or reverted |
| **Sun 4:00** | **FEATURE FREEZE** | |
| Sun 4:00–8:00 | Evidence screenshots + WRITEUP.md + README | Every claimed topic has evidence and five-part paragraph |
| Sun 8:00–9:00 | Final verification (§8) + submit | Submitted |
| Mon AM | Buffer only. Re-check that the live URL loads before noon. | |

**[HUMAN]** Confirm the submission mechanism (Gradescope / Canvas / Ed) and any required format (PDF vs. repo link) on Ed by Sunday afternoon.

---

## 8. Final verification (run against the live deployment before submitting)

- [ ] Fresh `git clone` on a clean machine/dir → `make up` → app + dashboard work (true one-command reproduction)
- [ ] Live app URL works from an external network; an analysis returns 4.00 TFLOPS / memory for 20 / 500 / 8
- [ ] Live Grafana loads read-only without login and shows non-zero data
- [ ] CI is green on the final `main` commit
- [ ] No secrets in the repo: `git log -p | grep -iE "webhook|password=|BEGIN .*PRIVATE"` shows only placeholders
- [ ] `.env` and `secrets/` are gitignored and absent from history
- [ ] WRITEUP.md: every claimed topic has all five parts and an evidence screenshot; the pillar matrix uses words; unclaimed or failed items are removed or listed as "not claimed"
- [ ] The "CI pipeline" vs "CI/CD" wording matches what actually exists
- [ ] All image tags and Python deps pinned (`grep -n latest compose.yaml Dockerfile` → nothing)
- [ ] The EC2 instance is left running; Elastic IP attached
- [ ] Submitted, with repo URL, live URL, and dashboard URL in the submission text

---

## 9. Changes from v1 of the plan (for the humans)

1. **Added the four Cushion topics** (Makefile, pre-commit, blackbox health checks, alerting), each under about 40 minutes and each officially listed, plus two timeboxed Stretch topics. All are claimed only if fully working.
2. **Write-up now also names an alternative *tool*** for each topic, not just the manual baseline. The spec defines a topic as "has an alternative you could have picked", and the paragraph requirement covers the manual baseline, so we cover both.
3. **Pinned exact metric names**, so the PromQL in the dashboard and alerts is guaranteed to match the code. The route label uses the route template to stop scanner traffic from blowing up label cardinality.
4. **Grafana is public read-only (anonymous Viewer)** so graders can verify the topic live instead of relying only on screenshots. Prometheus and Alertmanager stay private.
5. **Fixed hidden blockers:** the slim image has no curl (Python healthcheck instead); Ubuntu plus Docker's install script brings in the compose and buildx plugins; t3.small instead of micro; Elastic IP; reboot survival.
6. **CI now runs the whole stack** (`compose up --wait` plus monitoring verification) and lints configs with `promtool`/`amtool`, not just a single-container smoke test.
7. **Compose gets a dev override with hot reload**, to match the spec's wording "Docker Compose for local development".
8. **Schedule rebuilt** for the time actually left (Sat 4 PM → Mon noon), with a hard feature freeze.
