# PayNudge developer commands. Run from the repository root inside WSL (docs/adr/0001).
SHELL := /usr/bin/env bash
.SHELLFLAGS := -euo pipefail -c
.DEFAULT_GOAL := help

COMPOSE := docker compose --file deploy/local/docker-compose.yml
# The production file, validated with the placeholder values of its .env.example (ADR 0022).
PROD_COMPOSE := docker compose --project-name paynudge-prodtest --env-file deploy/prod/.env.example \
	--file deploy/prod/docker-compose.yml
# The test images run the linters too, so no Python or Node.js tools are needed on the host.
TEST_RUN := $(COMPOSE) --profile test run --rm --build
# Workflow linter, pinned by digest (docs/versions.md). It also runs shellcheck on every `run:`.
ACTIONLINT_IMAGE := rhysd/actionlint:1.7.12@sha256:b1934ee5f1c509618f2508e6eb47ee0d3520686341fec936f3b79331f9315667

# ---- Security scanners (ADR 0015). Each runs as a container pinned by digest, as the calling
# user, with the repository mounted read-only; only reports/ (ignored by Git) is writable.
GITLEAKS_IMAGE := ghcr.io/gitleaks/gitleaks:v8.30.1@sha256:c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f
TRIVY_IMAGE := aquasec/trivy:0.77.0@sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36
HADOLINT_IMAGE := hadolint/hadolint:v2.16.1@sha256:e34c5043282e5d76212d5aff8e0cf002fb9348d6ccf19bd487b4a4675a16ff6d
SYFT_IMAGE := anchore/syft:v1.57.2@sha256:e97e20b6e6d1699c60296b66ab337941724f9bd06ac279d893eda89601fc4b2a
GRYPE_IMAGE := anchore/grype:v0.122.1@sha256:661583704a253c0448ed63998b5ea2cd9d5a76ee71eedc4aed439b8ce3e93a1c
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
TRIVY_COMMON := --cache-dir /cache --disable-telemetry --skip-version-check --ignorefile .trivyignore.yaml
TRIVY_FLAGS := $(TRIVY_COMMON) --skip-dirs $(REPORTS)
# The database is downloaded once by `trivy-db`; the scans then use that copy.
TRIVY_FS = $(TRIVY) fs $(TRIVY_FLAGS) --skip-db-update --scanners vuln --quiet
TRIVY_CONFIG = $(TRIVY) config $(TRIVY_FLAGS) --quiet

# ---- Image scans and SBOMs (ADR 0015). `make build` creates paynudge-<name>:<IMAGE_TAG>; each image
# is saved as a tar file (about 260 MB, outside the repository) that the scanners read through a
# read-only mount, so no scanner gets the Docker socket. The release workflow works on one image
# per job: `make build scan-images sbom IMAGE_NAMES=api IMAGE_TAG=<full git SHA>` (ADR 0016).
IMAGE_NAMES := api worker web
IMAGE_TAG ?= local
# The Compose service that builds each image: the api image is built by the one-shot `migrations`
# service (the `api` service only runs it).
BUILD_SERVICES = $(patsubst api,migrations,$(IMAGE_NAMES))
IMAGES_DIR ?= $(HOME)/.cache/paynudge/images
GRYPE_CACHE ?= $(HOME)/.cache/grype
IMAGE_SCAN_RUN = $(SCAN_RUN) --volume "$(IMAGES_DIR):/images:ro"
TRIVY_IMG = $(IMAGE_SCAN_RUN) --volume "$(TRIVY_CACHE):/cache" $(TRIVY_IMAGE) image $(TRIVY_COMMON) \
	--skip-db-update --scanners vuln --quiet
# Syft and Grype would otherwise ask GitHub for a newer release on every run. Their images have no
# /tmp a non-root user can write to (Docker's default tmpfs is root-only too), and Syft unpacks the
# image layers there: give them a world-writable tmpfs.
TMPFS := --tmpfs /tmp:mode=1777
SYFT = $(IMAGE_SCAN_RUN) $(TMPFS) --env SYFT_CHECK_FOR_APP_UPDATE=false $(SYFT_IMAGE)
GRYPE = $(SCAN_RUN) $(TMPFS) --volume "$(GRYPE_CACHE):/cache" --env GRYPE_DB_CACHE_DIR=/cache \
	--env GRYPE_CHECK_FOR_APP_UPDATE=false $(GRYPE_IMAGE)

# ---- Terraform (ADR 0018). The terraform CLI installed in WSL (docs/versions.md); these targets
# never reach AWS: init without the backend, then fmt and validate. Plan and apply are run by the
# owner only (docs/runbooks/terraform-bootstrap.md).
TERRAFORM ?= terraform
TF_ROOTS := infra/terraform/bootstrap infra/terraform/envs/prod

.PHONY: help env up down logs ps seed test lint lint-workflows check-pins config build e2e \
	prod-local-up prod-local-check prod-local-down ansible-check ansible-test ansible-apply backup-test deploy-test deploy-workflow-test \
	scan scan-secrets scan-deps scan-config scan-dockerfiles trivy-cache trivy-db \
	image-tars scan-images sbom grype-cache tf-check tf-fmt tf-validate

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

config: env ## Validate the local and production compose files
	$(COMPOSE) --profile test --profile tools config --quiet && echo "compose config (local): OK"
	$(PROD_COMPOSE) config --quiet && echo "compose config (prod, placeholder values): OK"
	$(PROD_COMPOSE) --file deploy/prod/compose.local-test.yml --profile test config --quiet \
		&& echo "compose config (prod local test): OK"

prod-local-up: ## Start the production stack locally (local images, Caddy's local CA, Mailpit); needs `make build` and `make down`
	bash deploy/prod/local-test.sh up

prod-local-check: ## Check the local production stack: routing, headers, TLS, ports, networks, e2e through Caddy
	bash deploy/prod/local-test.sh check

prod-local-down: ## Stop the local production stack and delete its volumes
	bash deploy/prod/local-test.sh down

# ---- Ansible (ADR 0023). ANSIBLE_CONFIG is set explicitly: Ansible ignores an ansible.cfg in a
# world-writable directory, which the repository under /mnt/d is.
ANSIBLE_ENV := ANSIBLE_CONFIG=infra/ansible/ansible.cfg
ansible-check: ## Syntax check of the playbook (example inventory) and shellcheck on deploy.sh and backup.sh (no server needed)
	$(ANSIBLE_ENV) ansible-playbook --syntax-check --inventory infra/ansible/inventory.example.yml infra/ansible/playbook.yml
	docker run --rm --volume "$(CURDIR):/repo:ro" --workdir /repo --entrypoint shellcheck $(ACTIONLINT_IMAGE) \
		infra/ansible/roles/paynudge/files/deploy.sh infra/ansible/roles/backup/files/backup.sh \
		infra/ansible/test-in-container.sh infra/ansible/test-backup-local.sh infra/ansible/test-deploy-local.sh
	@echo "ansible-check: OK"

deploy-workflow-test: ## ShellCheck and test the deploy workflow's scripts with stand-ins (no AWS, no GitHub, no server)
	docker run --rm --volume "$(CURDIR):/repo:ro" --workdir /repo --entrypoint shellcheck $(ACTIONLINT_IMAGE) \
		.github/scripts/ssm-deploy.sh .github/scripts/smoke-test.sh .github/scripts/test-deploy-workflow.sh
	bash .github/scripts/test-deploy-workflow.sh

deploy-test: ## Run deploy.sh through deployments, failures and rollbacks with stand-ins (no AWS, no Docker, no server)
	bash infra/ansible/test-deploy-local.sh

ansible-test: ## Run the playbook twice against a local Amazon Linux 2023 container; the second run must change nothing
	bash infra/ansible/test-in-container.sh

backup-test: ## Run backup.sh against the local production stack (needs make prod-local-up), stand-ins for AWS, then restore the dump
	bash infra/ansible/test-backup-local.sh

ansible-apply: ## Owner only: configure the server from infra/ansible/inventory.yml (docs/runbooks/first-deploy.md)
	@test -f infra/ansible/inventory.yml || { echo "copy infra/ansible/inventory.example.yml to inventory.yml first" >&2; exit 1; }
	$(ANSIBLE_ENV) ansible-playbook --inventory infra/ansible/inventory.yml infra/ansible/playbook.yml

build: env ## Build the api, worker and web runtime images as paynudge-<name>:<IMAGE_TAG> (no push)
	IMAGE_TAG="$(IMAGE_TAG)" $(COMPOSE) build $(BUILD_SERVICES)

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

scan-config: | $(REPORTS) trivy-cache ## Trivy config on the Dockerfiles and Terraform (Ansible later); fails on HIGH or CRITICAL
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

tf-check: tf-fmt tf-validate ## Terraform fmt -check and validate on every root module (no AWS access)

tf-fmt: ## Fail if a Terraform file under infra/terraform is not formatted
	$(TERRAFORM) fmt -check -recursive -diff infra/terraform
	@echo "terraform fmt: OK"

# -lockfile=readonly: fail instead of changing a committed .terraform.lock.hcl.
# TF_DATA_DIR: a separate working directory per root module, outside the repository. Once the
# owner has run `terraform init` with the S3 backend, the module's own .terraform/ records that
# backend, and even `init -backend=false` then looks for AWS credentials. Validation never needs
# them, so it never uses that directory.
TF_VALIDATE_DIR ?= $(HOME)/.cache/paynudge/tf-validate
tf-validate: ## terraform init -backend=false, then terraform validate, in each root module
	@for dir in $(TF_ROOTS); do \
		echo "== $$dir"; \
		export TF_DATA_DIR="$(TF_VALIDATE_DIR)/$${dir//\//_}"; \
		$(TERRAFORM) -chdir="$$dir" init -backend=false -input=false -lockfile=readonly -no-color > /dev/null; \
		$(TERRAFORM) -chdir="$$dir" validate -no-color; \
	done

image-tars: ## Save the three runtime images from `make build` as tar files for the scanners (only if changed)
	@bash .github/scripts/save-images.sh "$(IMAGES_DIR)" "$(IMAGE_TAG)" $(IMAGE_NAMES)

# Every image is scanned and reported first; the gate then fails if any of them has a finding.
scan-images: $(addprefix scan-image-,$(IMAGE_NAMES)) ## Trivy image on the three runtime images; fails on a CRITICAL that has a fix, reports HIGH
	@failed=""; for name in $(IMAGE_NAMES); do \
		$(TRIVY_IMG) --input /images/$$name.tar --severity CRITICAL --ignore-unfixed --exit-code 1 \
			> /dev/null || failed="$$failed $$name"; \
	done; \
	if [[ -n $$failed ]]; then \
		echo "trivy image: FAILED for$$failed, a CRITICAL vulnerability with a fix is listed above" >&2; exit 1; \
	fi
	@echo "trivy image: no CRITICAL vulnerability with a fix available in $(IMAGE_NAMES)"

# The text report leaves out Trivy's summary table, which lists every Python package (about 100
# rows) and would fill the job summary; the JSON report has everything.
scan-image-%: image-tars trivy-db
	$(TRIVY_IMG) --input /images/$*.tar --format json --output $(REPORTS)/trivy-image-$*.json
	$(TRIVY_IMG) --input /images/$*.tar --severity HIGH,CRITICAL --table-mode detailed \
		| tee $(REPORTS)/trivy-image-$*.txt

grype-cache: | $(REPORTS)
	@mkdir -p "$(GRYPE_CACHE)"

sbom: $(addprefix sbom-,$(IMAGE_NAMES)) ## Syft SBOM (SPDX JSON) of each runtime image, then Grype on each SBOM (report only)
	@echo "sbom: OK ($(REPORTS)/sbom-*.spdx.json; Grype reports only, it never fails the build)"

sbom-%: image-tars grype-cache
	$(SYFT) scan docker-archive:/images/$*.tar --source-name paynudge-$* --source-version $(IMAGE_TAG) \
		--output spdx-json=$(REPORTS)/sbom-$*.spdx.json
	$(GRYPE) sbom:$(REPORTS)/sbom-$*.spdx.json --output table --output json=$(REPORTS)/grype-$*.json \
		| tee $(REPORTS)/grype-$*.txt
