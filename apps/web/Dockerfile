# PayNudge web image (Next.js, standalone output).
# Base images are pinned by digest; versions are recorded in docs/versions.md.

# ---- deps: install exactly what package-lock.json lists (integrity hashes checked) ----
FROM node:26.14.0-trixie-slim@sha256:0266f6c9d930c7e62881a56f737231ea23fc02b0e96703da0784a09032f71389 AS deps
# No usage data to Vercel and no npm update checks during builds and checks.
ENV NEXT_TELEMETRY_DISABLED=1 \
    NPM_CONFIG_UPDATE_NOTIFIER=false
WORKDIR /src
COPY package.json package-lock.json ./
# --ignore-scripts: no package may run an install script during the build.
RUN --mount=type=cache,target=/root/.npm \
    npm ci --ignore-scripts --no-audit --no-fund

# ---- check: ESLint, the TypeScript compiler and the unit tests; `make lint` and `make test` only ----
FROM deps AS check
# The API's currency table, so currencies.test.ts can check that the web's copy matches it.
# `api` is a named build context (deploy/local/docker-compose.yml, service web-check). Only this
# stage uses it: the runtime image is built without it. Hadolint cannot see build contexts.
# hadolint ignore=DL3022
COPY --from=api src/paynudge/currencies.py /api/currencies.py
ENV API_CURRENCIES_PY=/api/currencies.py
COPY . .
CMD ["npm", "test"]

# ---- build: compile the app into .next/standalone ----
FROM deps AS build
COPY . .
# sharp is only loaded by the image optimizer, which next.config.ts turns off (saves 19 MB).
RUN npm run build \
    && rm -rf .next/standalone/node_modules/sharp .next/standalone/node_modules/@img

# ---- node-base: the same pinned Node.js image without npm, C headers or package managers ----
FROM node:26.14.0-trixie-slim@sha256:0266f6c9d930c7e62881a56f737231ea23fc02b0e96703da0784a09032f71389 AS node-base
RUN rm -rf /usr/local/lib/node_modules /usr/local/include/node \
        /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack \
        /usr/local/bin/yarn /usr/local/bin/yarnpkg /opt/yarn-* \
    && groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app

# ---- runtime: Node.js and the standalone server; no npm, no source, no dev dependencies ----
# Deleting files in a later layer only hides them: their bytes stay in the base image's layer.
# Copying the trimmed filesystem into an empty image leaves npm (19 MB) and the headers (7 MB)
# out for real, which keeps the image well under the 300 MB limit (NFR-02). It also removes
# npm's own bundled packages from what Trivy scans in Phase 2.
FROM scratch AS runtime
# Copying the whole trimmed filesystem is the point of this stage (see above).
# hadolint ignore=DL3067
COPY --from=node-base / /
WORKDIR /app
ENV PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0
# Owned by root and read-only for the app user, which cannot change its own code.
COPY --from=build /src/.next/standalone ./
COPY --from=build /src/.next/static ./.next/static
USER 10001:10001
EXPOSE 3000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD ["node", "-e", "fetch('http://127.0.0.1:3000/healthz').then(r => process.exit(r.ok ? 0 : 1), () => process.exit(1))"]
CMD ["node", "server.js"]
