# CIS 1912 Final Project — WRITEUP

## Project

**Name:** GPU Roofline Lab

**Hosted URL (staff must be able to access it):** https://roofline.tmarhguy.com
Fallback EIP: http://18.207.63.201/
Read-only Grafana dashboard: https://grafana.roofline.tmarhguy.com

**Repo / branch submitted:** https://github.com/tmarhguy/roofline · `main`
**Docs:** https://tmarhguy.github.io/roofline/
**Evidence:** [`media/`](media/) (numbered screenshots)

**How to run it:**

```bash
git clone https://github.com/tmarhguy/roofline.git && cd roofline
make up                       # creates .env + secrets placeholder, builds, starts, waits until healthy
open http://localhost:8000    # app
open http://localhost:3000    # Grafana (anonymous Viewer)
```

The product is intentionally hackathon-sized: a pure roofline model, a FastAPI layer, and one static page. Most of the work is deployment and developer experience — containers, one-command setup, CI, tests, metrics, dashboards, health checks, and alerting on AWS EC2.

<p align="center">
  <img src="media/12-live-app.png" alt="Live GPU Roofline Lab UI" width="70%">
</p>

---

## Topics

### Topic 1: Dockerfile

**Pillar(s):** Reproducibility, Portability

**What it does here:** `Dockerfile` builds the app on pinned `python:3.12.16-slim` with exact `requirements.txt` pins, runs as non-root `appuser`, and declares a `HEALTHCHECK` on `/health`. The same image runs on laptops, GitHub Actions, and EC2.

**Without this approach:** Install Python and every dependency by hand on each machine (laptop, CI runner, EC2).

**Problems that causes:** Version drift between environments, unrepeatable builds, and production-only bugs that are hard to reproduce.

<p align="center">
  <img src="media/01-docker-build.png" alt="Docker build and non-root appuser" width="70%">
</p>

### Topic 2: Docker Compose for local development

**Pillar(s):** Reproducibility, Portability

**What it does here:** `compose.yaml` defines the app plus Prometheus, Blackbox, Alertmanager, and Grafana with pinned tags, volumes, secrets, and `restart: unless-stopped`. `compose.dev.yaml` adds hot reload. The same file runs locally, in CI, and on EC2.

**Without this approach:** Five hand-typed `docker run` commands with a hand-made network, volumes, and start order.

**Problems that causes:** Undocumented wiring, missed flags, wrong start order, and a stack that only one person knows how to bring up.

<p align="center">
  <img src="media/02-compose-ps.png" alt="Compose services healthy" width="70%">
</p>

<p align="center">
  <img src="media/15-docker-desktop.png" alt="Docker Desktop project view" width="70%">
</p>

<p align="center">
  <img src="media/03-dev-reload.png" alt="Uvicorn hot reload" width="70%">
</p>

### Topic 3: CI/CD pipeline (GitHub Actions)

**Pillar(s):** Reproducibility, Portability

**What it does here:** `.github/workflows/ci.yml` runs lint, pytest (coverage ≥ 90%), config checks (`promtool` / `amtool`), then builds the image and smoke-tests the full Compose stack on every push and PR.

**Without this approach:** Developers remember to run tests and builds by hand before every merge.

**Problems that causes:** Steps get skipped; regressions and broken configs reach `main` and the live host.

<p align="center">
  <img src="media/05-ci-green.png" alt="Green CI workflow graph" width="70%">
</p>

<p align="center">
  <img src="media/17-github-checks-green.png" alt="All GitHub checks passed" width="70%">
</p>

### Topic 4: Automated tests in CI

**Pillar(s):** Reproducibility

**What it does here:** Pytest covers the roofline model (memory/compute/ridge/invalid inputs) and the FastAPI API (exact example response, 422 cases, metric increments). `promtool test rules` unit-tests alert rules. CI fails under 90% coverage.

**Without this approach:** Manual clicking through the UI before each change.

**Problems that causes:** Inconsistent checks and missed edge cases (inf/NaN, ridge point, metric labels).

<p align="center">
  <img src="media/04-pytest.png" alt="Pytest with 100% coverage" width="70%">
</p>

### Topic 5: Metrics (Prometheus)

**Pillar(s):** Observability

**What it does here:** The app exports request rate, latency histograms, analysis counts, and bottleneck labels; Prometheus scrapes the app, Blackbox, and itself every 15 s from version-controlled config on the EC2 host.

**Without this approach:** SSH in and grep logs when something looks wrong.

**Problems that causes:** No history, no rates or percentiles, and no shared view of how the service behaves over time.

<p align="center">
  <img src="media/07-prom-targets.png" alt="Prometheus targets UP" width="70%">
</p>

<p align="center">
  <img src="media/16-app-scrape-logs.png" alt="App scrape and health logs" width="70%">
</p>

### Topic 6: Dashboards (Grafana)

**Pillar(s):** Observability

**What it does here:** Grafana is provisioned from git (`monitoring/grafana/`) with a fixed Prometheus datasource and the “Roofline Lab: Operations” dashboard (UP/DOWN, health probe, traffic, P95, bottlenecks). Anonymous Viewer is enabled at https://grafana.roofline.tmarhguy.com for staff.

**Without this approach:** Ad-hoc PromQL in the Prometheus UI, or dashboards clicked together by hand in the browser.

**Problems that causes:** Views are not shareable; hand-built dashboards disappear when the container or volume is recreated.

<p align="center">
  <img src="media/08-grafana.png" alt="Grafana operations dashboard" width="70%">
</p>

### Topic 7: One-command setup (Makefile)

**Pillar(s):** Reproducibility, Portability

**What it does here:** `Makefile` targets (`setup`, `up`, `dev`, `test`, `check`, `smoke`, `verify`, `traffic`, …) are the single documented entry point. CI and EC2 use the same targets as local development.

**Without this approach:** A README full of copy-paste command sequences for every task.

**Problems that causes:** Typos, missed steps, and slow onboarding whenever someone new clones the repo.

<p align="center">
  <img src="media/02-compose-ps.png" alt="Stack from one-command setup" width="70%">
</p>

### Topic 8: Pre-commit hooks

**Pillar(s):** Reproducibility

**What it does here:** `.pre-commit-config.yaml` runs ruff, YAML/JSON checks, large-file and private-key detection locally; the same hooks run in the CI `lint` job so `--no-verify` cannot bypass them on `main`.

**Without this approach:** Reviewers catch formatting issues and leaked keys by eye.

**Problems that causes:** Inconsistent style; a leaked key stays in git history permanently.

<p align="center">
  <img src="media/11-precommit-block.png" alt="Pre-commit blocks private key" width="70%">
</p>

### Topic 9: Uptime / health check monitoring

**Pillar(s):** Observability

**What it does here:** Docker `HEALTHCHECK` gates Compose startup; Blackbox exporter probes `GET /health` every 15 s and feeds Prometheus and the Grafana PASS/FAIL panel.

**Without this approach:** Notice outages only when a user (or grader) reports that the site is down.

**Problems that causes:** Silent downtime and delayed response when the process is hung or the endpoint fails.

<p align="center">
  <img src="media/07-prom-targets.png" alt="Blackbox / scrape targets UP" width="70%">
</p>

<p align="center">
  <img src="media/16-app-scrape-logs.png" alt="Health and metrics probes in app logs" width="70%">
</p>

### Topic 10: Alerting

**Pillar(s):** Observability

**What it does here:** Prometheus alert rules (`RooflineAppDown`, `RooflineHealthProbeFailing`, `RooflineHighP95Latency`) route through Alertmanager to a Discord webhook (Compose secret). Critical rules are unit-tested with `promtool` in CI.

**Without this approach:** Someone watches dashboards continuously for scrape failures and latency spikes.

**Problems that causes:** Failures sit unnoticed until a human happens to look; no push notification when the service is down.

<p align="center">
  <img src="media/09-alert-firing.png" alt="Alert FIRING in Prometheus" width="70%">
</p>

<p align="center">
  <img src="media/10-discord-firing.png" alt="Discord firing alert" width="70%">
</p>

<p align="center">
  <img src="media/10-discord-resolved.png" alt="Discord resolved alert" width="70%">
</p>

### Additional practice: TLS (Caddy)

HTTPS via the Compose `tls` profile; Caddy terminates certificates for both hostnames and blocks public `/metrics`.

<p align="center">
  <img src="media/13-tls.png" alt="TLS padlock and blocked metrics" width="70%">
</p>

---

## Pillar coverage check

**Reproducibility:** covered by Topic(s) 1, 2, 3, 4, 7, 8
**Portability:** covered by Topic(s) 1, 2, 3, 7
**Observability:** covered by Topic(s) 5, 6, 9, 10

---

## Implementation evidence

| File | Shows |
|---|---|
| [`01-docker-build.png`](media/01-docker-build.png) | Build + non-root `appuser` |
| [`02-compose-ps.png`](media/02-compose-ps.png) | Full stack healthy |
| [`03-dev-reload.png`](media/03-dev-reload.png) | Hot reload |
| [`04-pytest.png`](media/04-pytest.png) | Tests + coverage gate |
| [`05-ci-green.png`](media/05-ci-green.png) | Green CI workflow graph |
| [`07-prom-targets.png`](media/07-prom-targets.png) | Targets UP |
| [`08-grafana.png`](media/08-grafana.png) | Live Grafana dashboard |
| [`09-alert-firing.png`](media/09-alert-firing.png) | Alert FIRING |
| [`10-discord-firing.png`](media/10-discord-firing.png) | Discord firing |
| [`10-discord-resolved.png`](media/10-discord-resolved.png) | Discord resolved |
| [`11-precommit-block.png`](media/11-precommit-block.png) | Private-key hook |
| [`12-live-app.png`](media/12-live-app.png) | Live app UI |
| [`13-tls.png`](media/13-tls.png) | TLS + `/metrics` blocked |
| [`15-docker-desktop.png`](media/15-docker-desktop.png) | Docker Desktop stack |
| [`16-app-scrape-logs.png`](media/16-app-scrape-logs.png) | Health/metrics scrapes |
| [`17-github-checks-green.png`](media/17-github-checks-green.png) | All checks passed (CI + Docs) |

Index: [`media/README.md`](media/README.md).

---

## Pre-submission checklist

- [x] Hosted project is up on AWS and reachable at https://roofline.tmarhguy.com or http://18.207.63.201/ (staff can access it)
- [x] WRITEUP.md is at the root of the submitted code
- [x] At least four topics, covering Reproducibility, Portability, and Observability
- [x] Each topic has pillar(s), what would have to be done without it, and what problems that causes
- [ ] Submitted on Gradescope (zip of code, or GitHub repo + branch) — not a PDF
- [ ] Submitted before Mon Dec 7, 12:00pm ET — and before the 11:50am meeting with Prof. Jing Li that day
- [ ] No late due date is shown in Gradescope — treat noon as hard
