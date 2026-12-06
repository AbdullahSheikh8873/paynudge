# PayNudge API image. Also used by the one-shot `migrations` container.
# Base images are pinned by digest; versions are recorded in docs/versions.md.

# uv is copied in as a single static binary; it never reaches the runtime stage.
FROM ghcr.io/astral-sh/uv:0.13.12@sha256:9a080616fc96583cc7014041433121eec66b0e00d255a25b4d9ba81397716fbb AS uv

# ---- build: install locked dependencies into a self-contained virtual environment ----
FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /src
# Dependencies first, so code changes do not invalidate this layer.
COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable

# ---- test: dev dependencies and the test suite; used by `make test` and `make lint` only ----
FROM build AS test
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked
COPY alembic.ini ./
COPY alembic ./alembic
COPY tests ./tests
ENV PATH=/opt/venv/bin:$PATH
CMD ["pytest"]

# ---- runtime: Python, the virtual environment and the migrations; no uv, no pip ----
FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS runtime
# pip is not needed at runtime; removing it shrinks the image and the attack surface.
RUN python -m pip uninstall --yes --quiet pip \
    && groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app
COPY --from=build /opt/venv /opt/venv
WORKDIR /app
COPY alembic.ini ./
COPY alembic ./alembic
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
USER 10001:10001
# 8000: HTTP API. 9100: Prometheus metrics, internal only (never published).
EXPOSE 8000 9100
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2)"]
# --no-proxy-headers: X-Forwarded-For is handled in the app, from TRUSTED_PROXY_IPS (ADR 0013).
CMD ["uvicorn", "--factory", "paynudge.api.app:create_app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--no-proxy-headers"]
