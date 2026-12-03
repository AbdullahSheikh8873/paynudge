# 0002. Python dependencies are managed and locked with uv

- Status: Accepted
- Date: 2026-12-03

## Context
`CLAUDE.md` rule 5 requires every Python dependency to be pinned by a lock file. The
specification names no tool for this. The lock must cover transitive dependencies, carry hashes,
and be usable both on a developer machine and inside a Docker build.

## Options considered
1. **pip-tools** (`pip-compile --generate-hashes`) — mature and simple, but two tools (pip-tools
   plus pip) and a separate requirements file per dependency group.
2. **uv** — one binary that resolves, locks (`uv.lock`, with hashes, all groups in one file),
   creates the virtual environment and installs. Much faster than pip, which matters for CI time
   (NFR-03). Ships as a container image, so the build can copy the binary in by digest.

## Decision
Use uv 0.13.12. Direct dependencies are pinned with `==` in `apps/api/pyproject.toml`;
`apps/api/uv.lock` pins every transitive dependency with hashes. `[tool.uv] required-version`
makes uv refuse to run at any other version. The Dockerfile copies the uv binary from
`ghcr.io/astral-sh/uv` pinned by digest into the build stage only; the runtime image contains
neither uv nor pip.

## Consequences
- Builds use `uv sync --locked`, which fails if `uv.lock` is out of date with `pyproject.toml`.
- Upgrading a dependency is an explicit change to `pyproject.toml` plus `uv lock`, recorded in
  `docs/versions.md`.
- Contributors need uv locally only to change dependencies; `make test` and `make lint` run
  inside the test image.
