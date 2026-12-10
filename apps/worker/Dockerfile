# PayNudge worker image: one image, two commands (ADR 0010).
#   python -m paynudge.worker       consumes the reminder queue and sends emails (default)
#   python -m paynudge.scheduler    queues due reminders every 15 minutes (--once: one run)
# The Python code is the same `paynudge` package as the API. It is passed in as the named build
# context "api" (apps/api), so nothing is copied between folders:
#   docker build --build-context api=apps/api apps/worker
# Base images are pinned by digest; versions are recorded in docs/versions.md.

FROM ghcr.io/astral-sh/uv:0.13.12@sha256:9a080616fc96583cc7014041433121eec66b0e00d255a25b4d9ba81397716fbb AS uv

# ---- build: install the locked dependencies and the package into a virtual environment ----
FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /src
# `api` is a named build context (apps/api), not a stage; Hadolint cannot see build contexts.
# hadolint ignore=DL3022
COPY --from=api pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project
# hadolint ignore=DL3022
COPY --from=api src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable

# ---- runtime: Python and the virtual environment only; no uv, no pip, no migrations ----
FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS runtime
RUN python -m pip uninstall --yes --quiet pip \
    && groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app
COPY --from=build /opt/venv /opt/venv
WORKDIR /app
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
USER 10001:10001
# No port: the worker and scheduler only make outgoing connections. Healthy means the loop
# touched its heartbeat file in the last 120 seconds (paynudge/heartbeat.py).
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-m", "paynudge.heartbeat", "120"]
CMD ["python", "-m", "paynudge.worker"]
