# 0001. Local toolchain runs in WSL Ubuntu

- Status: Accepted
- Date: 2026-12-03

## Context
The development machine runs Windows 11. The specification lists the tools to install locally
(Git, Docker, AWS CLI v2, Terraform, Ansible, Node.js, Python 3.12, `jq`) but does not say where
they run. Ansible has no supported Windows control node, and the production server is Linux.

## Options considered
1. **Native Windows tools** — no WSL needed; but Ansible cannot run natively, shell scripts
   (`deploy.sh`, `backup.sh`) and the Makefile need a POSIX shell, and line endings drift.
2. **Everything inside WSL 2 (Ubuntu 24.04)** — one Linux environment close to production,
   Ansible works, Docker Desktop's WSL integration provides the Docker engine; the repository on
   the Windows drive is reached through `/mnt/d`, which is slower for file-heavy operations.

## Decision
All project tooling is installed and run inside WSL 2 Ubuntu 24.04. Windows is used only for the
editor and browser. `.gitattributes` forces LF line endings so files are identical on both sides.

## Consequences
- Every command in the README, Makefile and runbooks assumes a bash shell inside WSL.
- File-heavy tasks (for example `npm install`) are slower across `/mnt/d`; if this becomes a
  problem, the repository can be cloned into the WSL home directory instead.
- A contributor on macOS or Linux needs no changes.
