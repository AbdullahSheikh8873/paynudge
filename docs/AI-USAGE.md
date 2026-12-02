# AI usage log

Every significant AI-assisted task is logged here on the same day (spec Section 8, template 12.3).

## 2026-12-03 — Phase 0 repository foundations

- Tool: Claude Code (desktop app), working through WSL Ubuntu
- Prompt intent: read `CLAUDE.md` and the spec, list the Phase 0 acceptance criteria, propose a
  plan, then create the repository skeleton, pinned pre-commit hooks, version register, ADR 0001,
  the manual AWS setup runbook and the tool-version evidence on branch `chore/phase-0-foundations`.
- What I accepted: the skeleton layout, MIT licence, `.editorconfig`, the pre-commit hook set
  pinned by commit SHA, installing Node.js 26.14.0 LTS and Gitleaks 8.30.1 from checksum-verified
  release archives, and recording the WSL toolchain choice as ADR 0001.
- What I rejected and why: the agent's assumption that the GitHub repository still had to be
  created and the first commit pushed to `main` — the repository already existed with branch
  protection on, so all work moved to a branch and a pull request.
- What I verified myself: _to be filled in by the owner_ (for example: reviewed each commit diff,
  ran `pre-commit run --all-files` and `gitleaks detect` locally, checked the runbook steps
  against the AWS console).
