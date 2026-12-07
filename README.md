<h1 align="center">GPU Roofline Lab</h1>
<p align="center"><strong>A hackathon-sized FastAPI app wrapped in a full DevOps stack — containers, CI, tests, metrics, dashboards, health checks, and alerting on AWS.</strong></p>
<p align="center">
  <a href="https://github.com/tmarhguy/roofline/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/tmarhguy/roofline/actions/workflows/ci.yml/badge.svg"></a>
  <a href="https://tmarhguy.github.io/roofline/"><img alt="Docs" src="https://img.shields.io/badge/docs-tmarhguy.github.io%2Froofline-011F5B"></a>
  <a href="WRITEUP.md"><img alt="Course: CIS 1912" src="https://img.shields.io/badge/course-CIS%201912-011F5B"></a>
  <img alt="Python 3.12" src="https://img.shields.io/badge/python-3.12-3776AB">
  <img alt="FastAPI" src="https://img.shields.io/badge/API-FastAPI-009688">
  <img alt="Docker Compose" src="https://img.shields.io/badge/runtime-Docker%20Compose-2496ED">
  <img alt="Prometheus" src="https://img.shields.io/badge/metrics-Prometheus-E6522C">
  <img alt="Grafana" src="https://img.shields.io/badge/dashboards-Grafana-F46800">
  <img alt="AWS EC2" src="https://img.shields.io/badge/host-AWS%20EC2-FF9900">
</p>

<p align="center">
  <strong>Live app:</strong> <a href="https://roofline.tmarhguy.com">https://roofline.tmarhguy.com</a>
  · <strong>Dashboard:</strong> <a href="https://grafana.roofline.tmarhguy.com">https://grafana.roofline.tmarhguy.com</a> (anonymous Viewer)
  · <strong>Docs:</strong> <a href="https://tmarhguy.github.io/roofline/">tmarhguy.github.io/roofline</a>
  · <strong>Write-up:</strong> <a href="WRITEUP.md">WRITEUP.md</a>
</p>

Given peak compute (TFLOPS), memory bandwidth (GB/s), and arithmetic intensity
(FLOP/byte), the service returns attainable throughput, memory- vs compute-bound
classification, utilization, the ridge point, and a log-log roofline chart. The
application is intentionally small. The project is the tooling around it:
reproducible builds, one-command setup, CI, automated tests, Prometheus metrics,
provisioned Grafana dashboards, black-box health probes, and Discord alerting —
all running on a single EC2 host.

**Jump to:** [quick start](#quick-start) · [make targets](#make-targets) ·
[API](#api) · [architecture](#architecture) · [evidence](#evidence) ·
[topics & pillars](#topics--pillars) · [deploy on EC2](#deploying-on-ec2) ·
[alerts](#alerts-to-discord) · [docs site](https://tmarhguy.github.io/roofline/) ·
[WRITEUP.md](WRITEUP.md)

<p align="center">
  <img src="media/12-live-app.png" alt="GPU Roofline Lab live UI" width="920">
</p>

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

## Make targets

| Target | Purpose |
|---|---|
| `make help` | List targets (default) |
| `make setup` | Create `.env` and `secrets/discord_webhook_url` placeholder if missing |
| `make install` | Local venv, dev dependencies, pre-commit git hook |
| `make up` / `make down` | Start / stop the full stack |
| `make dev` | Stack with hot reload of `app/` (no rebuild) |
| `make test` | pytest with 90% coverage gate |
| `make lint` | All pre-commit hooks on all files |
| `make check` | `compose config`, `promtool check config`, `promtool test rules`, `amtool check-config` |
| `make smoke` | API smoke test against the running app |
| `make verify` | Prometheus targets/rules, Alertmanager and Grafana checks |
| `make traffic URL=...` | Two minutes of mixed traffic so dashboards move |
| `make tunnel HOST=<EIP>` | Print the SSH tunnel command for Prometheus / Alertmanager |
| `make clean` | Stop and delete volumes |

## API

```bash
curl -s -X POST localhost:8000/api/analyze \
  -H 'Content-Type: application/json' \
  -d '{"peak_tflops": 20, "memory_bandwidth_gbps": 500, "arithmetic_intensity": 8}'
# {"attainable_tflops":4.0,"bottleneck":"memory","compute_utilization_percent":20.0,"ridge_point":40.0}
```

Also served: `GET /` (web UI), `GET /health`, `GET /metrics`. Invalid input
(non-positive, non-finite, missing, extra, or non-numeric fields) returns **422**.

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

## Evidence

Numbered screenshots live in [`media/`](media/) (index: [`media/README.md`](media/README.md)). Full captions and per-topic embeds are in [`WRITEUP.md`](WRITEUP.md).

<p align="center">
  <img src="media/08-grafana.png" alt="Grafana operations dashboard" width="48%">
  &nbsp;
  <img src="media/15-docker-desktop.png" alt="Docker Desktop Compose stack" width="48%">
</p>
<p align="center">
  <img src="media/05-ci-green.png" alt="Green CI on main" width="48%">
  &nbsp;
  <img src="media/10-discord-firing.png" alt="Discord firing alert" width="48%">
</p>
<p align="center">
  <img src="media/07-prom-targets.png" alt="Prometheus targets UP" width="48%">
  &nbsp;
  <img src="media/13-tls.png" alt="TLS padlock" width="48%">
</p>

| Shot | File |
|---|---|
| Dockerfile / non-root | [`01-docker-build.png`](media/01-docker-build.png) |
| Compose healthy | [`02-compose-ps.png`](media/02-compose-ps.png) |
| Hot reload | [`03-dev-reload.png`](media/03-dev-reload.png) |
| Pytest + coverage | [`04-pytest.png`](media/04-pytest.png) |
| CI green | [`05-ci-green.png`](media/05-ci-green.png) |
| Prometheus targets | [`07-prom-targets.png`](media/07-prom-targets.png) |
| Grafana | [`08-grafana.png`](media/08-grafana.png) |
| Alert FIRING | [`09-alert-firing.png`](media/09-alert-firing.png) |
| Discord firing / resolved | [`10-discord-firing.png`](media/10-discord-firing.png) · [`10-discord-resolved.png`](media/10-discord-resolved.png) |
| Pre-commit block | [`11-precommit-block.png`](media/11-precommit-block.png) |
| Live app | [`12-live-app.png`](media/12-live-app.png) |
| TLS | [`13-tls.png`](media/13-tls.png) |
| Docker Desktop | [`15-docker-desktop.png`](media/15-docker-desktop.png) |
| Scrape logs | [`16-app-scrape-logs.png`](media/16-app-scrape-logs.png) |

## Topics & pillars

Ten DevOps topics covering **Reproducibility**, **Portability**, and
**Observability**. Each claimed topic in the write-up names the pillar(s), the
manual baseline it replaces, and the alternative tool we did not pick.

| # | Topic | Pillars |
|---|---|---|
| 1 | Dockerfile | Reproducibility, Portability |
| 2 | Docker Compose | Reproducibility, Portability |
| 3 | CI pipeline (GitHub Actions) | Reproducibility, Portability |
| 4 | Automated tests in CI | Reproducibility |
| 5 | Metrics (Prometheus) | Observability |
| 6 | Dashboards (Grafana) | Observability |
| 7 | One-command setup (Makefile) | Reproducibility, Portability |
| 8 | Pre-commit hooks | Reproducibility |
| 9 | Health check monitoring (Blackbox) | Observability |
| 10 | Alerting (Alertmanager → Discord) | Observability |

Full explanations, architecture notes, reproduction steps, and evidence screenshots:
**[WRITEUP.md](WRITEUP.md)**.

## Deploying on EC2

Ubuntu 24.04 LTS, **t3.small**, 20 GB gp3, Elastic IP.

**DNS (wherever you manage `tmarhguy.com` — Vercel, Cloudflare, Route 53, …):** A records
for `roofline.tmarhguy.com` and `grafana.roofline.tmarhguy.com` → the Elastic IP.

| Hostname | Serves |
|---|---|
| https://roofline.tmarhguy.com | App (FastAPI + UI) |
| https://grafana.roofline.tmarhguy.com | Grafana (anonymous Viewer) |

```bash
./deploy/ec2-bootstrap.sh            # installs Docker, enables it at boot; log out and back in
git clone https://github.com/tmarhguy/roofline.git && cd roofline
make setup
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

Without TLS yet: set `APP_PORT=80`, leave `COMPOSE_PROFILES` unset, and open port 3000;
graders can use `http://roofline.tmarhguy.com` and `http://roofline.tmarhguy.com:3000`
until Caddy is enabled.

**Security group:** 22 from your IP only; 80 and 443 from anywhere (TLS); 3000 from
anywhere only if Grafana is still published directly. Leave 9090, 9093, and 9115
closed — reach them with `make tunnel HOST=<EIP>`.

Docker is enabled under systemd and every Compose service uses
`restart: unless-stopped`, so the stack returns after reboot.

Optional: pull-based deploy with health-gated rollback (`scripts/deploy.sh`).

## Alerts to Discord

Alertmanager reads the webhook URL from `secrets/discord_webhook_url`
(gitignored, mounted as a Compose secret). Replace the placeholder with a real
webhook (Discord → Server Settings → Integrations → Webhooks), keep the file
mode `644`, then `docker compose restart alertmanager`.
