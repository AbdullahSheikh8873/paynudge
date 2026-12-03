# PayNudge developer commands. Run from the repository root inside WSL (docs/adr/0001).
SHELL := /usr/bin/env bash
.SHELLFLAGS := -euo pipefail -c
.DEFAULT_GOAL := help

COMPOSE := docker compose --file deploy/local/docker-compose.yml
# The test image runs the linters too, so no Python tools are needed on the host.
TEST_RUN := $(COMPOSE) --profile test run --rm --build

.PHONY: help env up down logs ps seed test lint config

help: ## List the available commands
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "} {printf "  %-8s %s\n", $$1, $$2}'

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

test: env ## Run pytest with coverage against real PostgreSQL and Redis containers
	$(TEST_RUN) api-test

lint: env ## Run ruff (lint and format check) on apps/api
	$(TEST_RUN) --no-deps api-test sh -c 'ruff check . && ruff format --check .'

config: env ## Validate the compose file
	$(COMPOSE) --profile test --profile tools config --quiet && echo "compose config: OK"
