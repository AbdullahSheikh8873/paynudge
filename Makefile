# PayNudge developer commands. Run from the repository root inside WSL (docs/adr/0001).
SHELL := /usr/bin/env bash
.SHELLFLAGS := -euo pipefail -c
.DEFAULT_GOAL := help

COMPOSE := docker compose --file deploy/local/docker-compose.yml
# The test images run the linters too, so no Python or Node.js tools are needed on the host.
TEST_RUN := $(COMPOSE) --profile test run --rm --build
# Workflow linter, pinned by digest (docs/versions.md). It also runs shellcheck on every `run:`.
ACTIONLINT_IMAGE := rhysd/actionlint:1.7.12@sha256:b1934ee5f1c509618f2508e6eb47ee0d3520686341fec936f3b79331f9315667

.PHONY: help env up down logs ps seed test lint lint-workflows check-pins config build e2e

help: ## List the available commands
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "} {printf "  %-15s %s\n", $$1, $$2}'

env: ## Create deploy/local/.env with random local-only passwords (never overwrites a value)
	@bash deploy/local/init-env.sh

up: env ## Build and start the local stack, then wait until every service is healthy
	$(COMPOSE) up --build --detach --wait

down: ## Stop the local stack (the database volume is kept)
	$(COMPOSE) --profile test --profile tools down --remove-orphans

seed: up ## Create the demo user demo@example.com with sample clients and invoices
	$(COMPOSE) --profile tools run --rm seed
	@echo "Log in as demo@example.com. The password is DEMO_PASSWORD in deploy/local/.env."

logs: ## Follow the logs of every service
	$(COMPOSE) logs --follow --tail=100

ps: ## Show the state of every container, including the finished migrations container
	$(COMPOSE) ps --all

test: env ## Run pytest with coverage (real PostgreSQL and Redis), then the web unit tests
	$(TEST_RUN) api-test
	$(TEST_RUN) --no-deps web-check npm test

e2e: up ## End-to-end smoke check of the Phase 1 flow against the running stack (fake data only)
	$(TEST_RUN) e2e

lint: env lint-workflows ## Lint the workflows, then ruff on apps/api, then ESLint and the TypeScript compiler on apps/web
	$(TEST_RUN) --no-deps api-test sh -c 'ruff check . && ruff format --check .'
	$(TEST_RUN) --no-deps web-check npm run lint

lint-workflows: check-pins ## Run actionlint (with shellcheck) on .github/workflows
	docker run --rm --user "$$(id -u):$$(id -g)" --volume "$(CURDIR):/repo:ro" --workdir /repo $(ACTIONLINT_IMAGE) -color
	@echo "actionlint: OK"

check-pins: ## Fail if an action is not pinned to a commit SHA or a workflow lacks least-privilege permissions
	@bash .github/scripts/check-pins.sh

config: env ## Validate the compose file
	$(COMPOSE) --profile test --profile tools config --quiet && echo "compose config: OK"

build: env ## Build the api, worker and web runtime images from the compose file (no push)
	$(COMPOSE) build migrations worker web
