# GPU Roofline Lab

A small FastAPI service that applies the roofline model to a GPU workload (peak TFLOPS, memory bandwidth, arithmetic intensity) and reports attainable throughput and the limiting resource. The app is intentionally small; the project is about the DevOps around it: containerization, one-command setup, CI, tests, metrics, dashboards, health checks and alerting. See `WRITEUP.md` for the graded write-up.

## Requirements

- Docker Engine with the Compose v2 plugin
- GNU make, bash, curl, python3 (for scripts and local tests)

## Quick start

```bash
git clone https://github.com/tmarhguy/cis1912-final.git roofline && cd roofline
make up        # creates .env + secrets placeholder, builds, starts, waits for healthy
```

| URL | What |
|---|---|
| http://localhost:8000 | App |
| http://localhost:3000 | Grafana (anonymous read-only; admin password in `.env`) |
| http://localhost:9090 | Prometheus (bound to 127.0.0.1) |
| http://localhost:9093 | Alertmanager (bound to 127.0.0.1) |

## Make targets

| Target | Purpose |
|---|---|
| `make help` | List targets |
| `make setup` | Create `.env` and `secrets/discord_webhook_url` placeholder if missing |
| `make install` | Local venv, dev dependencies, pre-commit git hook |
| `make up` / `make down` | Start / stop the full stack |
| `make dev` | Stack with hot reload of `app/` (no rebuild needed) |
| `make test` | pytest with 90% coverage gate |
| `make lint` | All pre-commit hooks on all files |
| `make check` | `compose config`, `promtool check config`, `promtool test rules`, `amtool check-config` |
| `make smoke` | API smoke test against the running app |
| `make verify` | Prometheus targets/rules, Alertmanager and Grafana checks |
| `make traffic URL=...` | Two minutes of mixed traffic so dashboards move |
| `make tunnel HOST=<EIP>` | Print the SSH tunnel command for Prometheus/Alertmanager |
| `make clean` | Stop and delete volumes |

## Alerts to Discord

Alertmanager reads the webhook URL from `secrets/discord_webhook_url` (gitignored, mounted as a Compose secret). Replace the placeholder with a real webhook (Discord: Server Settings, Integrations, Webhooks, New Webhook, Copy URL), keep the file mode `644`, then `docker compose restart alertmanager`.

## API

```bash
curl -s -X POST localhost:8000/api/analyze -H 'Content-Type: application/json' \
  -d '{"peak_tflops": 20, "memory_bandwidth_gbps": 500, "arithmetic_intensity": 8}'
# {"attainable_tflops":4.0,"bottleneck":"memory","compute_utilization_percent":20.0,"ridge_point":40.0}
```

`GET /health`, `GET /metrics`, and `GET /` (web UI) are also served. Invalid input (non-positive, non-finite, missing, extra or non-numeric fields) returns 422.

## Deploying on EC2 (Ubuntu 24.04)

```bash
./deploy/ec2-bootstrap.sh            # installs Docker, enables it at boot; log out and back in
git clone https://github.com/tmarhguy/cis1912-final.git roofline && cd roofline
make setup
# edit .env: APP_PORT=80 and a strong GRAFANA_ADMIN_PASSWORD
# paste the Discord webhook URL into secrets/discord_webhook_url
make up
```

Security group: 22 from your IP only; 80 and 3000 from anywhere; 443 only if TLS is enabled. Prometheus (9090), Alertmanager (9093) and Blackbox (9115) stay closed and are reached with `make tunnel HOST=<EIP>`.

Optional, see `final.md` phases 10 and 11: TLS through Caddy (`COMPOSE_PROFILES=tls`, `deploy/Caddyfile`) and pull-based deploy with automatic rollback (`scripts/deploy.sh` from cron).
