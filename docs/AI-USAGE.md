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
- What I verified myself (by hand, in the AWS and GitHub consoles and WSL):
  - Chose the Singapore region (`ap-southeast-1`), as my instructor asked.
  - Enabled MFA on the root user and on my IAM user, and confirmed the root user has no access keys.
  - Deleted an old inactive access key from my IAM user.
  - Created a 20 USD monthly budget with 4 alerts (50%, 80%, 100% actual, 100% forecast).
  - Set up a Cost Anomaly Detection subscription with a 5 USD threshold.
  - Turned on S3 Block Public Access for the whole account.
  - Checked my credits: about 154 USD available, expiring in May 2027.
  - Checked all regions and found no running instances or volumes, and no NAT gateways,
    Elastic IPs or VPC endpoints in Singapore.
  - Found my GitHub branch ruleset was Disabled and changed it to Active.
  - Installed Docker Compose 2.40.3 in WSL.
