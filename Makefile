# PayNudge developer commands. Run from the repository root inside WSL (docs/adr/0001).
SHELL := /usr/bin/env bash
.SHELLFLAGS := -euo pipefail -c
.DEFAULT_GOAL := help

COMPOSE := docker compose --file deploy/local/docker-compose.yml
# The test images run the linters too, so no Python or Node.js tools are needed on the host.
TEST_RUN := $(COMPOSE) --profile test run --rm --build
# Workflow linter, pinned by digest (docs/versions.md). It also runs shellcheck on every `run:`.
ACTIONLINT_IMAGE := rhysd/actionlint:1.7.12@sha256:b1934ee5f1c509618f2508e6eb47ee0d3520686341fec936f3b79331f9315667

# ---- Security scanners (ADR 0015). Each runs as a container pinned by digest, as the calling
# user, with the repository mounted read-only; only reports/ (ignored by Git) is writable.
GITLEAKS_IMAGE := ghcr.io/gitleaks/gitleaks:v8.30.1@sha256:c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f
TRIVY_IMAGE := aquasec/trivy:0.77.0@sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36
HADOLINT_IMAGE := hadolint/hadolint:v2.16.1@sha256:e34c5043282e5d76212d5aff8e0cf002fb9348d6ccf19bd487b4a4675a16ff6d
REPORTS := reports
# Trivy's vulnerability database and check bundle; CI caches this directory between runs.
TRIVY_CACHE ?= $(HOME)/.cache/trivy
DOCKERFILES := apps/api/Dockerfile apps/worker/Dockerfile apps/web/Dockerfile
# Optional git log range for scan-secrets, for example BASE..HEAD of a pull request.
GITLEAKS_LOG_OPTS ?=
GITLEAKS_REPORT ?= gitleaks
SCAN_RUN = docker run --rm --user "$$(id -u):$$(id -g)" --env HOME=/tmp \
	--volume "$(CURDIR):/repo:ro" --volume "$(CURDIR)/$(REPORTS):/repo/$(REPORTS)" --workdir /repo
TRIVY = $(SCAN_RUN) --volume "$(TRIVY_CACHE):/cache" $(TRIVY_IMAGE)
# No secret scanning in Trivy (Gitleaks is the one secret gate), no telemetry to Aqua.
TRIVY_FLAGS := --cache-dir /cache --disable-telemetry --skip-version-check \
	--ignorefile .trivyignore.yaml --skip-dirs $(REPORTS)
# The database is downloaded once by `trivy-db`; the scans then use that copy.
TRIVY_FS = $(TRIVY) fs $(TRIVY_FLAGS) --skip-db-update --scanners vuln --quiet
TRIVY_CONFIG = $(TRIVY) config $(TRIVY_FLAGS) --quiet

.PHONY: help env up down logs ps seed test lint lint-workflows check-pins config build e2e \
	scan scan-secrets scan-deps scan-config scan-dockerfiles trivy-cache trivy-db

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

scan: scan-secrets scan-deps scan-config scan-dockerfiles ## All source scans, as in CI: Gitleaks, Trivy fs, Trivy config, Hadolint (reports in reports/)
	@echo "scan: OK (reports in $(REPORTS)/)"

$(REPORTS):
	@mkdir -p $(REPORTS)

scan-secrets: | $(REPORTS) ## Gitleaks over the git history (all refs; GITLEAKS_LOG_OPTS=A..B for a range); fails on any finding
	$(SCAN_RUN) $(GITLEAKS_IMAGE) git --redact --verbose --no-banner --no-color \
		--report-format json --report-path $(REPORTS)/$(GITLEAKS_REPORT).json \
		$(if $(GITLEAKS_LOG_OPTS),--log-opts="$(GITLEAKS_LOG_OPTS)") . 2>&1 | tee $(REPORTS)/$(GITLEAKS_REPORT).txt

# Created here, as the calling user, before any container mounts them: Docker would create a
# missing mount source owned by root, and the scanners (not root) could not write to it.
trivy-cache: | $(REPORTS)
	@mkdir -p "$(TRIVY_CACHE)"

trivy-db: trivy-cache ## Download or refresh Trivy's vulnerability database into TRIVY_CACHE
	$(TRIVY) image --cache-dir /cache --disable-telemetry --skip-version-check --download-db-only --quiet

scan-deps: | $(REPORTS) trivy-db ## Trivy fs on uv.lock and package-lock.json; fails on a CRITICAL that has a fix, reports HIGH
	$(TRIVY_FS) --format json --output $(REPORTS)/trivy-fs.json .
	$(TRIVY_FS) --severity HIGH,CRITICAL . | tee $(REPORTS)/trivy-fs.txt
	@$(TRIVY_FS) --severity CRITICAL --ignore-unfixed --exit-code 1 . > /dev/null \
		|| { echo "trivy fs: FAILED, a CRITICAL vulnerability with a fix is listed above" >&2; exit 1; }
	@echo "trivy fs: no CRITICAL vulnerability with a fix available"

scan-config: | $(REPORTS) trivy-cache ## Trivy config on the Dockerfiles (and Terraform/Ansible later); fails on HIGH or CRITICAL
	$(TRIVY_CONFIG) --format json --output $(REPORTS)/trivy-config.json .
	$(TRIVY_CONFIG) . | tee $(REPORTS)/trivy-config.txt
	@$(TRIVY_CONFIG) --severity HIGH,CRITICAL --exit-code 1 . > /dev/null \
		|| { echo "trivy config: FAILED, a HIGH or CRITICAL misconfiguration is listed above" >&2; exit 1; }
	@echo "trivy config: no HIGH or CRITICAL misconfiguration (Compose files are not covered, ADR 0015)"

scan-dockerfiles: | $(REPORTS) ## Hadolint on the three Dockerfiles; fails on error level, shows warnings
	$(SCAN_RUN) $(HADOLINT_IMAGE) /bin/hadolint --config .hadolint.yaml --no-fail --format json \
		$(DOCKERFILES) > $(REPORTS)/hadolint.json
	$(SCAN_RUN) $(HADOLINT_IMAGE) /bin/hadolint --config .hadolint.yaml --no-color $(DOCKERFILES) 2>&1 \
		| tee $(REPORTS)/hadolint.txt
	@echo "hadolint: no error-level finding"
