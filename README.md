<h1 align="center">GPU Roofline Lab</h1>
<p align="center"><strong>A hackathon-sized FastAPI app wrapped in a full DevOps stack — containers, CI, tests, metrics, dashboards, health checks, and alerting on AWS.</strong></p>
<p align="center">
  <a href="https://github.com/tmarhguy/roofline/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/tmarhguy/roofline/actions/workflows/ci.yml/badge.svg"></a>
  <a href="https://tmarhguy.github.io/roofline/"><img alt="Docs" src="https://img.shields.io/badge/docs-tmarhguy.github.io%2Froofline-011F5B"></a>
  <a href="WRITEUP.md"><img alt="Course: CIS 1912" src="https://img.shields.io/badge/course-CIS%201912-011F5B"></a>
  <img alt="Docker Compose" src="https://img.shields.io/badge/runtime-Docker%20Compose-2496ED">
  <img alt="AWS EC2" src="https://img.shields.io/badge/host-AWS%20EC2-FF9900">
</p>

<p align="center">
  <strong>Live app:</strong> <a href="https://roofline.tmarhguy.com">https://roofline.tmarhguy.com</a>
  · <strong>Dashboard:</strong> <a href="https://grafana.roofline.tmarhguy.com">https://grafana.roofline.tmarhguy.com</a> (anonymous Viewer)
  · <strong>Docs:</strong> <a href="https://tmarhguy.github.io/roofline/">tmarhguy.github.io/roofline</a>
  · <strong>Write-up:</strong> <a href="WRITEUP.md">WRITEUP.md</a>
</p>

<p align="center">
  <img src="media/12-live-app.png" alt="GPU Roofline Lab live UI" width="70%">
</p>

Given peak compute (TFLOPS), memory bandwidth (GB/s), and arithmetic intensity
(FLOP/byte), the service returns attainable throughput, memory- vs compute-bound
classification, utilization, the ridge point, and a log-log roofline chart. The
application is intentionally small. The project is the tooling around it:
reproducible builds, one-command setup, CI, automated tests, Prometheus metrics,
provisioned Grafana dashboards, black-box health probes, and Discord alerting —
all running on a single EC2 host.

**Jump to:** [quick start](#quick-start) · [architecture](#architecture) ·
[observability](#observability) · [topics](#topics--pillars) ·
[deploy](#deploying-on-ec2) · [alerts](#alerts-to-discord) ·
[WRITEUP.md](WRITEUP.md)

## Quick start

**Requirements:** Docker Engine with the Compose v2 plugin, GNU make, bash, curl,
and python3 (for local tests and scripts).

```bash
git clone https://github.com/tmarhguy/roofline.git && cd roofline
make up                       # creates .env + secrets placeholder, builds, starts, waits until healthy
open http://localhost:8000    # app
open http://localhost:3000    # Grafana (anonymous read-only; admin password in .env)
make traffic                  # generate load so the panels move
make test check               # unit/API tests and config validation (run make install first for tests)
```

| URL | What |
|---|---|
| http://localhost:8000 | App (UI + API) |
| http://localhost:3000 | Grafana (anonymous Viewer; admin password in `.env`) |
| http://localhost:9090 | Prometheus (bound to `127.0.0.1`) |
| http://localhost:9093 | Alertmanager (bound to `127.0.0.1`) |

`make up` brings the whole stack — app, Prometheus, Grafana, Blackbox, Alertmanager:

<p align="center">
  <img src="media/02-compose-ps.png" alt="docker compose ps — all services healthy" width="70%">
</p>

<p align="center">
  <img src="media/15-docker-desktop.png" alt="Same stack in Docker Desktop" width="70%">
</p>

For local iteration, `make dev` enables hot reload:

<p align="center">
  <img src="media/03-dev-reload.png" alt="Uvicorn StatReload after editing app/main.py" width="70%">
</p>

<details>
<summary><strong>Make targets</strong></summary>

| Target | Purpose |
|---|---|
| `make help` | List targets (default) |
| `make setup` | Create `.env` and `secrets/discord_webhook_url` placeholder if missing |
| `make install` | Local venv, dev dependencies, pre-commit git hook |
| `make up` / `make down` | Start / stop the full stack |
| `make dev` | Stack with hot reload of `app/` (no rebuild) |
| `make test` | pytest with 90% coverage gate |
| `make lint` | All pre-commit hooks on all files |
| `make check` | `compose config`, `promtool` / `amtool` checks |
| `make smoke` | Internal API smoke (`localhost` / Compose). Not for the public HTTPS URL — Caddy blocks `/metrics` |
| `make verify` | Prometheus, Alertmanager, and Grafana checks |
| `make traffic URL=...` | Two minutes of mixed traffic so dashboards move |
| `make tunnel HOST=<EIP>` | SSH tunnel command for Prometheus / Alertmanager |
| `make clean` | Stop and delete volumes |

</details>

## API

```bash
curl -s -X POST localhost:8000/api/analyze \
  -H 'Content-Type: application/json' \
  -d '{"peak_tflops": 20, "memory_bandwidth_gbps": 500, "arithmetic_intensity": 8}'
# {"attainable_tflops":4.0,"bottleneck":"memory","compute_utilization_percent":20.0,"ridge_point":40.0}
```

Also served: `GET /` (web UI), `GET /health`, `GET /metrics`. Invalid input
(non-positive, non-finite, missing, extra, or non-numeric fields) returns **422**.

The image runs as non-root `appuser` with a healthcheck on `/health`:

<p align="center">
  <img src="media/01-docker-build.png" alt="Docker build and whoami appuser" width="70%">
</p>

## Architecture

One EC2 host, one Compose network. Public traffic hits Caddy; Prometheus stays on `127.0.0.1`.

```mermaid
flowchart LR
  users([Internet])

  subgraph edge [Public edge]
    caddy[Caddy TLS]
  end

  subgraph compose [Docker Compose]
    app[FastAPI app]
    prom[Prometheus]
    graf[Grafana]
    bb[Blackbox]
    am[Alertmanager]
  end

  discord([Discord])

  users -->|"roofline.tmarhguy.com"| caddy
  users -->|"grafana.roofline.tmarhguy.com"| caddy
  caddy --> app
  caddy --> graf
  prom -->|scrape /metrics| app
  prom -->|probe /health| bb
  bb -->|GET /health| app
  graf -->|PromQL| prom
  prom --> am --> discord
```

| Path | Role |
|---|---|
| Caddy → app | HTTPS UI + API; public `/metrics` blocked |
| Caddy → Grafana | Anonymous Viewer dashboard |
| Prometheus → app / Blackbox | Scrapes and health probe (private `:9090`) |
| Alertmanager → Discord | Push alerts from rule evaluations |

## Observability

Provisioned Grafana dashboard (anonymous Viewer) at
[grafana.roofline.tmarhguy.com](https://grafana.roofline.tmarhguy.com):

<p align="center">
  <img src="media/08-grafana.png" alt="Grafana operations dashboard" width="70%">
</p>

Prometheus scrapes the app, Blackbox, and itself (tunnel with `make tunnel`):

<p align="center">
  <img src="media/07-prom-targets.png" alt="Prometheus targets UP" width="70%">
</p>

<p align="center">
  <img src="media/16-app-scrape-logs.png" alt="App logs for /health and /metrics" width="70%">
</p>

## CI and tests

Every push runs lint, pytest (coverage ≥ 90%), config checks, and a Compose
integration smoke — plus the docs site build:

<p align="center">
  <img src="media/05-ci-green.png" alt="Green CI workflow on main" width="70%">
</p>

<p align="center">
  <img src="media/17-github-checks-green.png" alt="All GitHub checks passed" width="70%">
</p>

<p align="center">
  <img src="media/04-pytest.png" alt="pytest with 100% coverage" width="70%">
</p>

Pre-commit blocks leaked keys before they reach history:

<p align="center">
  <img src="media/11-precommit-block.png" alt="detect-private-key blocked the commit" width="70%">
</p>

## Topics & pillars

Ten DevOps topics covering **Reproducibility**, **Portability**, and
**Observability**. Full five-part paragraphs and captions live in
**[WRITEUP.md](WRITEUP.md)**; shot index in [`media/README.md`](media/README.md).

| # | Topic | Pillars |
|---|---|---|
| 1 | Dockerfile | Reproducibility, Portability |
| 2 | Docker Compose | Reproducibility, Portability |
| 3 | CI pipeline (GitHub Actions) — not claimed as CD | Reproducibility, Portability |
| 4 | Automated tests in CI | Reproducibility |
| 5 | Metrics (Prometheus) | Observability |
| 6 | Dashboards (Grafana) | Observability |
| 7 | One-command setup (Makefile) | Reproducibility, Portability |
| 8 | Pre-commit hooks | Reproducibility |
| 9 | Health check monitoring (Blackbox) | Observability |
| 10 | Alerting (Alertmanager → Discord) | Observability |

## Deploying on EC2

Ubuntu 24.04 LTS, **t3.small**, 20 GB gp3, Elastic IP.

**DNS:** A records for `roofline.tmarhguy.com` and `grafana.roofline.tmarhguy.com` → the Elastic IP.

| Hostname | Serves |
|---|---|
| https://roofline.tmarhguy.com | App (FastAPI + UI) |
| https://grafana.roofline.tmarhguy.com | Grafana (anonymous Viewer) |

```bash
git clone https://github.com/tmarhguy/roofline.git && cd roofline
./deploy/ec2-bootstrap.sh            # Docker + make; then log out and back in
# after re-login:
cd ~/roofline && make setup
# edit .env:
#   GRAFANA_ADMIN_PASSWORD=<strong>
#   DOMAIN=roofline.tmarhguy.com
#   GRAFANA_DOMAIN=grafana.roofline.tmarhguy.com
#   COMPOSE_PROFILES=tls
#   APP_BIND=127.0.0.1
#   APP_PORT=8000
# paste the Discord webhook URL into secrets/discord_webhook_url
make up
```

Staff reach the app and Grafana by **hostname** (TLS via Caddy). Raw Elastic IP HTTP redirects to HTTPS and is not a separate virtual host.

**Security group:** 22 from your IP only; 80 and 443 from anywhere (TLS). Leave 9090, 9093, 9115, and 3000 closed — Grafana is on `grafana.roofline.tmarhguy.com`; operators use `make tunnel HOST=<EIP>` for Prometheus / Alertmanager.

`make smoke` is for the app container directly (e.g. `http://localhost:8000`). Against https://roofline.tmarhguy.com it fails the `/metrics` check on purpose because Caddy returns 404 there.

Caddy terminates TLS and blocks public `/metrics`:

<p align="center">
  <img src="media/13-tls.png" alt="HTTPS padlock; /metrics blocked" width="70%">
</p>

## Alerts to Discord

Alertmanager reads the webhook URL from `secrets/discord_webhook_url`
(gitignored, mounted as a Compose secret). Replace the placeholder with a real
webhook (Discord → Server Settings → Integrations → Webhooks), keep the file
mode `644`, then `docker compose restart alertmanager`.

Stop the app → alert fires → Discord message; start it again → resolved:

<p align="center">
  <img src="media/09-alert-firing.png" alt="RooflineAppDown FIRING in Prometheus" width="70%">
</p>

<p align="center">
  <img src="media/10-discord-firing.png" alt="Discord critical alert" width="70%">
</p>

<p align="center">
  <img src="media/10-discord-resolved.png" alt="Discord resolved alert" width="70%">
</p>
