.DEFAULT_GOAL := help
SHELL := /bin/bash

VENV    ?= .venv
PYTHON  := $(if $(wildcard $(VENV)/bin/python),$(VENV)/bin/python,python3)
APP_PORT ?= $(or $(shell grep -E '^APP_PORT=' .env 2>/dev/null | cut -d= -f2),8000)
URL     ?= http://localhost:$(APP_PORT)
HOST    ?= <EIP>
COMPOSE := docker compose
DEV_COMPOSE := $(COMPOSE) -f compose.yaml -f compose.dev.yaml
PLACEHOLDER_WEBHOOK := https://discord.com/api/webhooks/000000000000000000/replace-me

.PHONY: help setup install up dev down logs test lint check smoke verify traffic tunnel clean docs docs-check docs-clean docs-open docs-diagrams

help: ## List targets
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  %-10s %s\n", $$1, $$2}'

setup: ## Create .env and secrets/discord_webhook_url placeholder if missing (idempotent)
	@test -f .env || { cp .env.example .env && echo "created .env from .env.example"; }
	@mkdir -p secrets
	@test -f secrets/discord_webhook_url || { echo "$(PLACEHOLDER_WEBHOOK)" > secrets/discord_webhook_url && echo "created secrets/discord_webhook_url placeholder"; }
	@chmod 644 secrets/discord_webhook_url

install: ## Python venv + dev dependencies + pre-commit git hook
	python3 -m venv $(VENV)
	$(VENV)/bin/pip install -r requirements-dev.txt
	$(VENV)/bin/pre-commit install

up: setup ## Build and start the full stack, wait until healthy
	$(COMPOSE) up -d --build --wait

dev: setup ## Start the stack with hot reload for app/
	$(DEV_COMPOSE) up --build

down: ## Stop the stack
	$(COMPOSE) down

logs: ## Follow logs from all services
	$(COMPOSE) logs -f --tail=100

test: ## Run pytest with the 90% coverage gate
	$(PYTHON) -m pytest --cov=app --cov-report=term-missing --cov-fail-under=90

lint: ## Run every pre-commit hook on all files
	$(PYTHON) -m pre_commit run --all-files

check: setup ## Validate compose, Prometheus, alert-rule tests and Alertmanager configs
	$(COMPOSE) config --quiet
	$(COMPOSE) run --rm --no-deps --entrypoint promtool prometheus check config /etc/prometheus/prometheus.yml
	$(COMPOSE) run --rm --no-deps --entrypoint promtool prometheus test rules /etc/prometheus/alerts.test.yml
	$(COMPOSE) run --rm --no-deps --entrypoint amtool alertmanager check-config /etc/alertmanager/alertmanager.yml

smoke: ## Smoke test the running app
	./scripts/smoke.sh http://localhost:$(APP_PORT)

verify: ## Verify Prometheus targets, rules, Alertmanager and Grafana
	./scripts/verify-monitoring.sh

traffic: ## Generate 2 minutes of traffic (URL=http://host:port)
	python3 scripts/traffic.py --url $(URL) --seconds 120

tunnel: ## Print the SSH tunnel command for private Prometheus/Alertmanager (HOST=<EIP>)
	@echo "ssh -L 9090:localhost:9090 -L 9093:localhost:9093 ubuntu@$(HOST)"

clean: ## Stop the stack and delete volumes
	$(COMPOSE) down -v


docs: ## Build the Asciidoctor documentation site into build/docs
	bash scripts/build-docs.sh

docs-clean: ## Remove build/docs
	rm -rf build/docs

docs-open: docs ## Build docs and serve on http://127.0.0.1:8000
	python3 -m http.server --bind 127.0.0.1 --directory build/docs 8000

docs-diagrams: ## Render docs/diagrams/*.json into docs/images/*.svg
	python3 scripts/render-docs-diagrams.py

docs-check: docs ## Build docs and run static validation
	python3 scripts/render-docs-diagrams.py --check
	python3 scripts/check-docs.py
	python3 scripts/test-docs-template.py
