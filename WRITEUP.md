# GPU Roofline Lab: CIS 1912 Final Project

**Team:** TODO · **Repo:** https://github.com/tmarhguy/cis1912-final · **Live app:** https://roofline.tmarhguy.com · **Dashboard (read-only):** https://grafana.roofline.tmarhguy.com

<!-- Before submitting: replace Team TODO, add screenshots to docs/evidence/, and delete any topic whose acceptance checks did not pass (or move it to "Additional practices (not claimed)"). -->

## Project Overview

GPU Roofline Lab is a small web service that applies the roofline performance model to a GPU workload. Given peak compute (TFLOPS), memory bandwidth (GB/s) and arithmetic intensity (FLOP/byte), it returns attainable throughput, whether the workload is memory- or compute-bound, utilization and the ridge point, and draws a log-log roofline chart. The application is hackathon-sized on purpose: a pure model function, a FastAPI layer and a single static page. The focus of the project is the DevOps tooling around it: containerization, one-command setup, CI, automated tests, metrics, dashboards, health monitoring and alerting, deployed on AWS.

## Live AWS Deployment

- **Instance:** EC2 t3.small, Ubuntu 24.04 LTS, 20 GB gp3. t3.small rather than t3.micro because Prometheus and Grafana together are tight on 1 GB of RAM.
- **Address:** an Elastic IP behind branded DNS — `roofline.tmarhguy.com` (app) and `grafana.roofline.tmarhguy.com` (Grafana). Both A records point at the EIP so the public URLs stay stable across stop/start.
- **Public URLs:** https://roofline.tmarhguy.com (app) and https://grafana.roofline.tmarhguy.com (anonymous Viewer). TLS is terminated by Caddy (`COMPOSE_PROFILES=tls`); Caddy also blocks public `/metrics`.
- **Security group:**
  - 22 from our IP only: administration over SSH, not exposed to the internet.
  - 80 and 443 from anywhere: HTTP→HTTPS redirect and the app / Grafana via Caddy.
  - 3000 closed once Grafana is only reached through Caddy (open it only for a non-TLS interim). Admin still requires the password in `.env`.
  - 9090 (Prometheus), 9093 (Alertmanager), 9115 (Blackbox) closed. Compose binds Prometheus and Alertmanager to 127.0.0.1, and we reach them through `ssh -L` (`make tunnel`).
- **Boot survival:** Docker is enabled under systemd and every service has `restart: unless-stopped`, so the stack returns after `sudo reboot`.

## System Architecture

```
                 internet
                    |
        +-----------+------------------------+
        | :443 roofline.tmarhguy.com         | :443 grafana.roofline.tmarhguy.com
        v                                    v
  +-----------+                        +-----------+
  |   Caddy   |----------------------->|  Grafana  |  (anonymous Viewer)
  |   TLS     |                        +-----+-----+
  +-----+-----+                              | PromQL (provisioned datasource)
        | reverse_proxy app:8000             v
        v                              +-------------+
  +-----------+   scrape               |  Prometheus | ---alerts--> Alertmanager --> Discord
  |    app    | <--------------------- +------+------+              127.0.0.1:9093
  |  FastAPI  |                               | scrape /probe
  | /metrics  |                        +------v------+
  | /health   | <----- GET /health ----|  Blackbox   |
  +-----------+                        +-------------+
  All containers on one Docker Compose network on a single EC2 host.
  Prometheus is bound to 127.0.0.1:9090 (SSH tunnel only).
  Public /metrics is blocked at Caddy; Prometheus scrapes app:8000 on the Compose network.
```

## Pillar Coverage Matrix

| Topic | Reproducibility | Portability | Observability |
|---|---|---|---|
| 1. Dockerfile | Pinned base image and dependencies give the same runtime on every build | Same image runs on laptops, CI runners and EC2 | Declares a container health check |
| 2. Docker Compose | Whole stack, versions and wiring defined in one file | Runs on any host with Docker Engine | Runs the monitoring services next to the app |
| 3. CI pipeline | Every change is linted, tested and built the same way | Proves the stack starts on a clean Linux runner | |
| 4. Automated tests | Behaviour is checked by code, not by hand | | |
| 5. Metrics (Prometheus) | Scrape and rule config in version control | | Request rate, latency, error and domain metrics |
| 6. Dashboards (Grafana) | Datasource and dashboard provisioned from files | | At-a-glance health and traffic view |
| 7. Makefile | Single documented entry point per task | Same commands on macOS, Linux and CI | |
| 8. Pre-commit hooks | Same formatting and safety checks locally and in CI | | |
| 9. Health check monitoring | | | Black-box probe of `/health` plus Docker HEALTHCHECK |
| 10. Alerting | Alert rules as code with unit tests | | Pushes failures to Discord instead of waiting for someone to look |

## DevOps Topics

### 1. Dockerfile

**What:** `Dockerfile` builds the app on `python:3.12.16-slim` with exact-pinned dependencies from `requirements.txt`, runs as a non-root `appuser` (UID 10001), and declares a `HEALTHCHECK` that calls `/health` using Python's `urllib`, because the slim image ships no curl. `.dockerignore` keeps tests, monitoring config, `.env` and secrets out of the build context. **Decisions:** a slim base keeps the image small; dependencies are copied and installed before the app code so code edits reuse the cached dependency layer; non-root limits the impact of a compromise. **Pillars:** *Reproducibility*: the runtime, dependency versions and start command are version-controlled, so every build produces the same environment. *Portability*: the identical image runs on our laptops, in the GitHub Actions runner and on EC2. **Without it:** each machine would need Python and every dependency installed by hand, versions would drift between developers and the server, and production-only bugs would be hard to reproduce. **Alternative:** Cloud Native Buildpacks can build an image with no Dockerfile, but they hide the decisions we wanted explicit (base image, user, health check). Podman would work equally well, but Docker is what both EC2 and GitHub runners support out of the box.

### 2. Docker Compose for Local Development

**What:** `compose.yaml` defines the app, Prometheus, Blackbox exporter, Alertmanager and Grafana with pinned image tags, named volumes, a Compose secret for the Discord webhook and `restart: unless-stopped`. `compose.dev.yaml` overrides the app with `uvicorn --reload` and a bind mount of `app/`, so `make dev` reloads on save with no rebuild. **Decisions:** Prometheus waits for `app` to be `service_healthy`; Prometheus and Alertmanager publish only on 127.0.0.1; the Grafana admin password is required through `${GRAFANA_ADMIN_PASSWORD:?}` so the stack refuses to start with an unset password. **Pillars:** *Reproducibility*: the entire five-service topology and its versions are one reviewed file. *Portability*: the same file runs on a laptop, in CI and on EC2. **Without it:** five hand-typed `docker run` commands with a hand-made network, volumes and start order, which is error-prone and undocumented. **Alternative:** Kubernetes (kind or minikube) would give the same declarative model, but its orchestration overhead is not justified for a single host.

### 3. CI Pipeline (GitHub Actions)

**What:** `.github/workflows/ci.yml` runs on every push to `main` and every pull request. Three jobs run in parallel: `lint` (all pre-commit hooks), `test` (pytest with coverage gate) and `config-check` (`make check`: `compose config`, `promtool check config`, `promtool test rules`, `amtool check-config`). Only if all three pass does `integration` build the image, smoke-test it as a standalone container, bring up the full stack with `docker compose up --wait`, and run `smoke.sh` and `verify-monitoring.sh` against it. **Decisions:** `concurrency` cancels superseded runs; config checks reuse the image tags from `compose.yaml` so tool versions are pinned in one place; `main` is protected and requires all four checks. **Pillars:** *Reproducibility*: every change goes through the same steps on a clean runner. *Portability*: proves the stack starts on a machine that is not ours. **Without it:** developers would have to remember to run tests and builds before every merge; steps get skipped and regressions reach `main`. **Alternative:** GitLab CI or Jenkins; the repository is already on GitHub, and Jenkins would need a server we would have to operate.

### 4. Automated Tests in CI

**What:** `tests/test_roofline.py` parametrizes the model over the memory-bound case, the compute-bound case, the exact ridge point, floating-point noise just below the ridge, and every invalid input (zero, negative, inf, -inf, NaN, strings, booleans). `tests/test_api.py` uses FastAPI's `TestClient` for `/health`, `/`, the exact example response, 422 for zero, negative, missing, extra, string, out-of-range and raw `Infinity` bodies, and checks that `roofline_analyses_total` and `roofline_bottleneck_total{bottleneck="memory"}` increase by exactly 1 per analysis. `alerts.test.yml` unit-tests the alert rules with `promtool`. CI fails below 90% coverage (currently 100%). **Decisions:** a mutation check (changing `/ 1000` to `/ 100` in `roofline.py`) makes 3 tests fail, so the tests check values, not just that code runs. The raw-`Infinity` test caught a real bug: FastAPI's default 422 handler echoes the input back and crashed with a 500 on non-finite floats, so we added a handler that omits it. **Pillar:** *Reproducibility*: correctness is checked identically on every commit. **Without it:** manual clicking through the UI, which is inconsistent and misses edge cases like inf/NaN and the ridge point. **Alternative:** `unittest` or manual QA; pytest needs less boilerplate and has fixtures and parametrize.

### 5. Metrics (Prometheus)

**What:** `app/main.py` exposes `http_requests_total{method,route,status}`, `http_request_duration_seconds` (histogram), `roofline_analyses_total` and `roofline_bottleneck_total{bottleneck}`, recorded in middleware. `monitoring/prometheus/prometheus.yml` scrapes the app, the Blackbox exporter and Prometheus itself every 15 s with 15 days of retention. **Decisions:** the `route` label is the route template (or `unmatched`), so internet scanners requesting random paths cannot blow up label cardinality on the public instance; both bottleneck label values are pre-initialized so they show as 0 before first use; metric names are fixed so dashboard and alert queries are guaranteed to match. **Pillar:** *Observability*: rates, error ratios and latency percentiles over time. **Without it:** SSH in and grep logs, with no history and no rates or percentiles. **Alternative:** CloudWatch or Datadog; both add cost and vendor lock-in, and Prometheus's pull model fits a self-hosted single-host stack.

### 6. Dashboards (Grafana)

**What:** `monitoring/grafana/provisioning/` defines the Prometheus datasource (fixed `uid: prometheus`) and a file-based dashboard provider; `monitoring/grafana/dashboards/roofline-ops.json` is the "Roofline Lab: Operations" dashboard: app scrape status (UP/DOWN), health probe (PASS/FAIL), total analyses, request rate by route, P95 latency, rejected inputs per minute and bottleneck distribution. It is the default home dashboard. **Decisions:** provisioning with `allowUiUpdates: false` and `disableDeletion: true` makes git the source of truth, so removing the Grafana container and volume brings the dashboard back with no clicks; anonymous Viewer lets graders inspect it live while edits need the admin password. **Pillar:** *Observability*: one shareable, at-a-glance view of health and traffic. **Without it:** ad-hoc PromQL in the Prometheus UI, which is not shareable; dashboards clicked together by hand are lost on rebuild. **Alternative:** CloudWatch dashboards or the Prometheus UI; neither gives us provisioning-as-code for this stack, and the Prometheus UI has weak visuals.

### 7. One-Command Setup (Makefile)

**What:** `Makefile` with `help` (default), `setup`, `install`, `up`, `dev`, `down`, `logs`, `test`, `lint`, `check`, `smoke`, `verify`, `traffic`, `tunnel` and `clean`. **Decisions:** `make setup` is idempotent and creates `.env` and a placeholder webhook secret, so a fresh clone plus `make up` starts the whole stack and waits until it is healthy; `make check` runs `promtool` and `amtool` through `docker compose run`, reusing the pinned images instead of requiring local installs; CI calls the same targets (`make setup`, `make check`) that developers do. **Pillars:** *Reproducibility*: each task has one documented command. *Portability*: `make` ships on macOS and Linux, and the same targets run in CI and on EC2. **Without it:** a README full of copy-paste commands, which leads to typos, missed steps and onboarding friction. **Alternative:** `just` or Task; both are nicer syntax but an extra install, while `make` is already everywhere.

### 8. Pre-commit Hooks

**What:** `.pre-commit-config.yaml` pins `pre-commit-hooks` v6.0.0 (trailing whitespace, end of file, YAML and JSON validity, large files, private-key detection, merge conflict markers) and `ruff-pre-commit` v0.17.6 (`ruff-check --fix` and `ruff-format`). `make install` installs the git hook; the CI `lint` job runs the same hooks so they cannot be bypassed with `--no-verify`. **Decisions:** YAML and JSON checks catch broken Compose, Prometheus and dashboard files before they reach CI; `detect-private-key` blocks a commit containing a `BEGIN ... PRIVATE KEY` header (the build spec, which quotes such a header as documentation, is excluded explicitly). **Pillar:** *Reproducibility*: every contributor and CI apply identical formatting and safety checks. **Without it:** reviewers would have to catch formatting and leaked keys by eye; a leaked key stays in git history permanently. **Alternative:** husky or lefthook; husky is Node-centric and lefthook is an extra binary, while pre-commit is Python-native like the rest of the project.

### 9. Uptime / Health Check Monitoring

**What:** two layers. The Dockerfile `HEALTHCHECK` lets Docker mark the app `(healthy)`, which Compose uses to gate Prometheus startup and `docker compose up --wait`. The Blackbox exporter (`monitoring/blackbox/blackbox.yml`) is scraped by Prometheus every 15 s and performs a real HTTP GET of `http://app:8000/health`, recording `probe_success` and latency. **Decisions:** the probe checks the endpoint from outside the app process, so it catches a hung server that still exports old metrics; it is shown on the dashboard as PASS/FAIL and drives the `RooflineHealthProbeFailing` alert. **Pillar:** *Observability*: we learn the service is down from a probe, not from a user. **Without it:** we notice outages when someone complains. **Alternative:** UptimeRobot or Route 53 health checks would probe from a true external vantage point, but they are external services; we kept the stack self-contained and list this as a limitation.

### 10. Alerting

**What:** `monitoring/prometheus/alerts.yml` defines `RooflineAppDown` (scrape failing for 1 min), `RooflineHealthProbeFailing` (probe failing for 1 min) and `RooflineHighP95Latency` (p95 above 500 ms for 5 min). `monitoring/alertmanager/alertmanager.yml` routes them to Discord with `send_resolved: true`. `alerts.test.yml` unit-tests both critical rules with `promtool test rules` in CI. **Decisions:** the Discord URL is a Compose secret read with `webhook_url_file`, so it never appears in git or in `docker inspect`; the trade-off is that the file must be mode 644 so Alertmanager's non-root user can read it, which is acceptable on a single-user host with the file in a gitignored directory. The `for:` durations avoid paging on a single failed scrape. **Pillar:** *Observability*: failures are pushed to us. **Without it:** someone has to watch dashboards around the clock. **Alternative:** Grafana alerting or CloudWatch alarms with SNS; we kept rules as code next to the metrics, where they are unit-testable with `promtool`.

## Additional practices (not claimed)

- **TLS certificates (Caddy):** `deploy/Caddyfile` and the `tls` Compose profile are prepared for `roofline.tmarhguy.com` and `grafana.roofline.tmarhguy.com` (automatic Let's Encrypt, public `/metrics` blocked). Not claimed unless verified on the live host.
- **Automated rollbacks:** `scripts/deploy.sh` implements pull-based deploy with health-gated rollback, intended for cron on EC2. Not claimed unless the rollback demo passes on the live host.

## Reproduction Instructions

```bash
git clone https://github.com/tmarhguy/cis1912-final.git roofline && cd roofline
make up                       # builds and starts everything, waits until healthy
open http://localhost:8000    # app
open http://localhost:3000    # Grafana, anonymous read-only
make traffic                  # generate load so the panels move
make test check               # unit/API tests and config validation (make install first for tests)
```

## Implementation Evidence

| Evidence | Topic |
|---|---|
| ![docker build](docs/evidence/01-docker-build.png) | 1 |
| ![compose ps](docs/evidence/02-compose-ps.png) | 2, 7 |
| ![dev reload](docs/evidence/03-dev-reload.png) | 2 |
| ![pytest](docs/evidence/04-pytest.png) | 4 |
| ![CI green](docs/evidence/05-ci-green.png) | 3 |
| ![CI red](docs/evidence/06-ci-red.png) | 3, 4 |
| ![Prometheus targets](docs/evidence/07-prom-targets.png) | 5, 9 |
| ![Grafana](docs/evidence/08-grafana.png) | 6 |
| ![Alert firing](docs/evidence/09-alert-firing.png) ![Discord](docs/evidence/10-discord.png) | 10 |
| ![pre-commit block](docs/evidence/11-precommit-block.png) | 8 |
| ![live app](docs/evidence/12-live-app-phone.png) | Deploy |

## Limitations

- Single EC2 instance with no high availability; an instance failure is an outage.
- The Blackbox exporter probes from inside the same host, so it is not a true external vantage point.
- Anonymous Grafana Viewer access is intentional, for grading.
- The app's `/metrics` endpoint is public unless the Caddy TLS profile is enabled (then it is blocked at the edge while Prometheus still scrapes internally).
- There is no real GPU; the app evaluates an analytical model.
