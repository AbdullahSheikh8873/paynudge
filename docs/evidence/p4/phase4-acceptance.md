# Phase 4 acceptance — server configuration and first deployment, criteria with the proof

Checked on 2026-12-22 on branch `docs/p4-evidence` (Phase 4 PR 6), on top of `main` at `f707bf9`
with Phase 4 PRs 1 to 5 (#24, #25, #26, #30, #33) and the evidence PR #32 merged. **All 6 criteria
pass.** "Pass" means an evidence file for it is in the repository. Files named below are in
`docs/evidence/p4/` unless a path is given.

The owner ran every command on the server and in AWS and took every screenshot. The AI agent ran no
`terraform`, `aws` or `ssh` command; it checked the files for private values and wrote this
document. The account ID, the Elastic IP, the hostname (it contains the IP), the bucket names and
the email addresses are removed or covered.

## Acceptance criteria (spec Section 6, Phase 4)

| ID | Criterion | Result | Evidence |
|---|---|---|---|
| P4-AC-01 | The playbook is idempotent: a second run reports zero changes | **Pass** | `p4-ansible-run2-redacted.txt`: full output of the second run on 2026-12-17, `ok=20 changed=0 failed=0`. `p4-pr5-hardening-redacted.txt`: the second run with the PR 5 roles (hardening, backup), `ok=32 changed=0 failed=0`, no handler ran. `make ansible-test` requires the same in a local container (`pr5-local-checks.txt`) |
| P4-AC-02 | The site is reachable over HTTPS with a valid certificate (padlock screenshot) | **Pass** | `p4-certificate.png`: Chrome's certificate viewer, issued by Let's Encrypt (`YE1`), valid from 17 December 2026 to 17 March 2027. `p4-server-checks-redacted.txt`: the same issuer and dates from `openssl`, and `/healthz` answers `{"status":"ok"}` to `curl` without `--insecure`, so the certificate is trusted. `p4-padlock.png`: the site in the browser (see "Known gaps") |
| P4-AC-03 | A real reminder email is delivered through SES to a verified address (screenshot) | **Pass** | `p4-ses-reminder-redacted.png`: "Overdue: invoice INV-2026-0001 was due on 2026-12-07", received via `amazonses.com`. `p4-ses-email-redacted.png`: the invoice email sent just before. The recipient is verified: `../p3/p3-ses-verified-1.png` and `-2.png`; the SES sandbox delivers to verified addresses only |
| P4-AC-04 | Rebooting the instance brings the stack back automatically through the systemd unit | **Pass** | `p4-pr5-hardening-redacted.txt`, section `sudo reboot`: 90 seconds after the reboot, `paynudge.service` is `active`, all seven containers are healthy with an uptime of about a minute, and `/healthz` is ok. This was the hardened server, after a kernel update |
| P4-AC-05 | `.env` on the server is mode `0600`, owned by the app user, and contains no value that exists in Git | **Pass** | `p4-server-checks-redacted.txt`: `600 paynudge:paynudge`, the eight variable names, and 0 matches in the whole Git history for each of the three values from SSM (`POSTGRES_PASSWORD`, `JWT_SECRET`, `EMAIL_FROM`). Read as "no secret": `AWS_REGION`, `LOG_LEVEL` and the release SHA in `IMAGE_TAG` are public and are in Git by design |
| P4-AC-06 | Only Caddy publishes host ports; `docker ps` shows no other published port | **Pass** | `p4-server-checks-redacted.txt`: only `paynudge-caddy-1` has host ports (`0.0.0.0:80->80` and `0.0.0.0:443->443`, and the same on IPv6). Entries without an arrow (`8000/tcp`, `9100/tcp`, `443/udp`, `2019/tcp`) are ports an image declares; they are not published on the host |

## Spec "Evidence to capture"

| Spec item | Where |
|---|---|
| Padlock screenshot | `p4-certificate.png`, `p4-padlock.png` |
| Ansible idempotency run | `p4-ansible-run2-redacted.txt`, `p4-pr5-hardening-redacted.txt` |
| SES email screenshot | `p4-ses-reminder-redacted.png`, `p4-ses-email-redacted.png` |
| `docker ps` output | `p4-server-checks-redacted.txt` (AC-06) |

Other files: `p4-first-deploy-redacted.txt` (the first `deploy.sh` run),
`p4-ansible-run3-redacted.txt` (the switch to the production certificate, `changed=2` as expected),
and the local checks of PRs 3 to 5 (`pr3-local-test.txt`, `pr4-ansible-test.txt`,
`pr5-local-checks.txt`).

## Phase 4 tasks (spec Section 6) at a glance

| Task | Result | Where |
|---|---|---|
| 1. Ansible: Docker, Compose, app user, log rotation, updates, SSH, systemd unit, `deploy.sh`, `backup.sh` | Done, with two changes the owner approved: Amazon Linux's `docker` package instead of Docker's repository (which does not support Amazon Linux 2023), and Docker's own log rotation instead of `logrotate` | PRs #30 and #33, ADRs 0023 and 0024 |
| 2. `deploy/prod/docker-compose.yml` | Done | PR #26, ADR 0022 |
| 3. `deploy/prod/Caddyfile` | Done; Caddy runs as UID 10002 with no capability since PR #33 | PRs #26 and #33, ADRs 0022 and 0024 |
| 4. Run the playbook, then `deploy.sh` once by hand | Done on 2026-12-17, release `8dd6b9c` | `p4-first-deploy-redacted.txt` |
| 5. End-to-end flow in production with SES | Done on 2026-12-17 | P4-AC-03 |

Hardening checked on the server (`p4-pr5-hardening-redacted.txt`): password and root login over SSH
are refused; Caddy runs as UID 10002 with `CapEff` zero; no security update is left to install; the
instance role gets `AccessDenied` for listing, reading and deleting backups.

## Done early for Phase 6

The backup came with Phase 4 PR 5, so the owner did these two Phase 6 checks on 2026-12-21. They are
counted in Phase 6, not here.

| ID | Criterion | State | Evidence in `docs/evidence/p6/` |
|---|---|---|---|
| P6-AC-01 | A backup object exists in S3 with a dated key | Done | `p6-first-backup-redacted.txt`: `postgres/2026/12/21/paynudge-20261221T222122Z.dump`, 14952 bytes, in the backup log and in the S3 listing |
| P6-AC-02 | A restore has been performed and timed; RTO and RPO are recorded | Done | `p6-restore-drill-redacted.txt`: RTO 346 s, RPO about 9 minutes at the drill (at most 24 hours while the server runs), row counts equal; table in [`restore.md`](../../runbooks/restore.md) |

## Known gaps (honest list)

- **The nightly timer has not been seen firing by itself yet.** The first backup was started by hand;
  the timer is active with a next run (`p4-pr5-hardening-redacted.txt`). The check is in step 8 of
  [`server-hardening-backup.md`](../../runbooks/server-hardening-backup.md) and belongs to Phase 6
  task 1. **Closed on 2026-12-23:** it ran by itself on two nights
  ([p6-backup-timer-check.md](../p6/p6-backup-timer-check.md)).
- **`p4-padlock.png` shows no padlock.** This Chrome version shows a settings icon in its place, and
  the address is covered. The proof of the certificate is `p4-certificate.png` and the `openssl`
  output.
- **Both emails landed in Gmail's spam folder.** The likely reason is that the project has no
  sender domain of its own (SES sandbox, a verified single address). Delivery works; a real product
  would send from its own domain with SPF and DKIM.
- **The pasted server outputs are the owner's shortened copies**, not full console logs:
  `p4-pr5-hardening-redacted.txt`, `p4-server-checks-redacted.txt` and the restore drill. The agent
  compared the second playbook run and the first backup with the owner's raw logs, and they match.
- **The server runs release `8dd6b9c`.** Later merges changed no application code (`apps/`), only
  infrastructure, the production stack files (applied by the playbook) and documentation.
