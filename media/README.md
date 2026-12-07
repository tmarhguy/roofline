# Evidence screenshots

Numbered PNGs for the CIS 1912 write-up, README gallery, and docs site.
Canonical path is **`media/`** (not duplicated under `docs/evidence/`).

| File | Shows | Topic |
|---|---|---|
| `01-docker-build.png` | Image build + `whoami` → `appuser` | 1 |
| `02-compose-ps.png` | Full stack healthy from Compose | 2, 7 |
| `03-dev-reload.png` | Uvicorn StatReload on edit | 2 |
| `04-pytest.png` | 31 passed, coverage ≥ 90% | 4 |
| `05-ci-green.png` | Green GitHub Actions workflow graph | 3 |
| `07-prom-targets.png` | Prometheus targets UP (SSH tunnel) | 5, 9 |
| `08-grafana.png` | Provisioned operations dashboard | 6 |
| `09-alert-firing.png` | `RooflineAppDown` FIRING | 10 |
| `10-discord-firing.png` | Discord critical alert | 10 |
| `10-discord-resolved.png` | Discord resolved alert | 10 |
| `11-precommit-block.png` | `detect-private-key` blocks commit | 8 |
| `12-live-app.png` | Live UI on branded host | Deploy |
| `13-tls.png` | HTTPS padlock; public `/metrics` blocked | 11 |
| `15-docker-desktop.png` | Compose project in Docker Desktop | 2 |
| `16-app-scrape-logs.png` | App logs: `/health` + `/metrics` 200s | 5, 9 |
| `17-github-checks-green.png` | All checks passed (CI + Docs) | 3 |

Gaps intentionally empty: `06-ci-red` (broken-test PR demo), `14-rollback-log` (stretch).
