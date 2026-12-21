# 0024. Server hardening (SSH, security updates, non-root Caddy) and nightly database backups

- Status: Accepted
- Date: 2026-12-21

## Context
Phase 4 still had to cover spec task 1's "harden SSH", "enable automatic security updates" and
"`backup.sh` with a nightly systemd timer" (SEC-15; P6-AC-01 later checks a dated object in S3).
ADR 0022 left Caddy running as root inside its container, and ADR 0023 left SSH and updates to this
PR. Fixed by earlier decisions: Ansible over SSH from the owner's machine (ADR 0023); the instance
role may only **upload** to the backup bucket, which is versioned and expires objects after 30
days (ADR 0019); the instance is stopped most nights to save money (ADR 0019). The owner asked for
no automatic reboot and for `latest` as the dnf release (plan approved 2026-12-21). The agent runs
no `aws`, `terraform` or `ssh` command.

## Decision

### SSH: a drop-in file, checked before it is used
`/etc/ssh/sshd_config.d/00-paynudge.conf`: `PermitRootLogin no`, `PasswordAuthentication no`,
`KbdInteractiveAuthentication no`, `PermitEmptyPasswords no`, `PubkeyAuthentication yes`,
`AuthenticationMethods publickey`, `X11Forwarding no`.
- **The name starts with `00`** because sshd keeps the first value it reads, and `sshd_config`
  includes the drop-ins in name order before its own lines. Amazon Linux's `50-redhat.conf` (which
  turns X11 forwarding on) and any cloud-init file come later and cannot override it.
- Ansible's `validate: sshd -t -f %s` refuses a file that does not parse; the handler then runs
  `sshd -t` on the whole configuration and only then **reloads** sshd (SIGHUP). Open sessions,
  including the one Ansible uses, are not touched. A task reads `sshd -T` (the values sshd really
  uses) on every run and fails the play if any of the seven values differs.
- Tested in the AMI's container image: `sshd -t` accepts the configuration, `sshd -T` shows the
  values; a file `00-aaa.conf` with `PasswordAuthentication yes` does win (so the check is needed),
  and a broken file is refused by `sshd -t` (exit 255).
- Lockout analysis: the owner and Ansible log in as `ec2-user` with a key, which stays allowed, and
  `ec2-user`'s passwordless sudo is not changed. Session Manager needs no SSH at all and remains
  the way back in.

### Security updates: dnf-automatic, security only, no automatic reboot, dnf follows `latest`
- `dnf-automatic` (4.14.0, Amazon Linux package) with `upgrade_type = security`,
  `apply_updates = yes`, `emit_via = stdio` (the journal); `dnf-automatic.timer` as shipped:
  daily at 06:00 UTC, up to 60 minutes of random delay, `Persistent=true`.
- **`/etc/dnf/vars/releasever` is `latest`.** Amazon Linux 2023 locks dnf to the repository of the
  AMI's release, and that repository never receives a later fix. Checked on 2026-12-21 in the
  container of the AMI's release: `dnf check-update --security` found **0** updates with the lock
  and **5** with `latest` (glibc, expat, dbus among them). Without this, dnf-automatic would run
  every day and install nothing.
- **No automatic reboot.** dnf-automatic 4.14 has no reboot setting and never reboots. A new kernel
  or glibc takes effect at the next start of the instance, which is stopped most nights anyway; a
  reboot in the middle of the day would cut the site for a minute with nobody watching.
  `dnf needs-restarting -r` shows whether a reboot is pending (runbook); it comes from
  `dnf-plugins-core`, which the role installs because the AMI's container image lacks it.
- Order in the playbook: `docker`, `swap`, then `hardening`. A fresh server installs Docker
  25.0.18 and dnf-automatic 4.14.0 from the AMI's release first, then dnf switches to `latest`.

### Caddy as a non-root user
- `user: "10002:10002"` (used by no other container), `cap_drop: [ALL]`, `no-new-privileges`,
  read-only root filesystem, as before. **No capability is added back.** Binding 80/443 needs
  none: Docker sets `net.ipv4.ip_unprivileged_port_start=0` in each container. The image gives
  `/usr/bin/caddy` the file capability `cap_net_bind_service=p` without the effective bit, so the
  binary starts with no capability at all (checked: `CapEff` is 0 in the running container).
- **`caddy-volumes`**, a one-shot service before `caddy`, runs `chown -R 10002:10002 /data /config`
  as root with only `CHOWN` and `DAC_READ_SEARCH`, no network and a read-only root filesystem. On
  the server the volume's certificates and ACME account belong to root (Caddy ran as root until
  now), so the first run hands them over and the certificate is kept; later runs change nothing.
  `CHOWN` alone migrates the volume but fails on the next run (`Permission denied` on Caddy's own
  0700 directories); `DAC_READ_SEARCH` lets root enter them. Both cases were tested on a volume.
- The local test's `e2e` container reads Caddy's local root certificate from the volume, so it now
  runs as UID 10002 too (test override only).

### Backups: `backup.sh`, a systemd service and a nightly timer
- **`/opt/paynudge/backup.sh`** (root, `0700`):
  1. Region from IMDSv2; the bucket `paynudge-backups-<account ID>` from `sts get-caller-identity`
     (as `deploy.sh`), so neither is written in the repository.
  2. Waits up to 2 minutes for `pg_isready` (after a boot the stack may still be starting).
  3. Logs every table's row count, taken just before the dump, for the restore drill.
  4. `pg_dump --format=custom --compress=6` **inside the postgres container, through its local
     socket**, which the image trusts: no password exists anywhere in the backup path.
  5. Refuses an empty file or one that `pg_restore --list` cannot read; then **one `PutObject`**
     with `--checksum-algorithm SHA256` (S3 refuses the upload if the bytes that arrive differ) and
     `--if-none-match '*'` (an existing object is never replaced). Both need only `s3:PutObject`.
  6. Logs the key, the size, the SHA-256 in hex (checked again after a download) and the duration.
- **Key:** `postgres/YYYY/MM/DD/paynudge-YYYYMMDDTHHMMSSZ.dump` (UTC), dated for P6-AC-01 and
  sorted by time in a listing.
- **`paynudge-backup.service`**: `Type=oneshot`, runs `backup.sh` as root (it uses
  `docker compose exec`; the docker group is root-equivalent anyway, ADR 0023), `PrivateTmp`,
  `NoNewPrivileges`, `UMask=0077`, low CPU and I/O priority; `After=paynudge.service`;
  `ConditionPathExists=/opt/paynudge/.env`, so before the first deployment it does nothing.
- **`paynudge-backup.timer`**: `OnCalendar=*-*-* 19:00:00 UTC` (03:00 in Singapore),
  `RandomizedDelaySec=10min`, **`Persistent=true`**. Most nights the instance is stopped at that
  hour; the missed run then happens right after the next boot, once `paynudge.service` has the
  stack up. So there is a backup for every day the server runs.
- **No secret in the log**: no `set -x`, no password in the path, and the script's own lines name
  neither the account ID nor the bucket. An AWS CLI error message may name the account ID (not a
  secret; the journal stays on the server).

### When a backup fails
Any failed step exits non-zero: the unit is marked **failed** (`systemctl --failed`,
`journalctl -u paynudge-backup`), the temporary dump is deleted, nothing partial is uploaded (a
`PutObject` is all or nothing), and the earlier backups are untouched (the role cannot delete or
overwrite). The timer tries again the next night. **There is no alert**: an email or SNS
notification would be a new service and a new permission; the restore runbook starts by checking
the date of the newest object, and Phase 6 (observability, stretch) is the place for an alert.

### Redis is not backed up
Redis holds only (1) the reminder queue, a list of reminder ids, and (2) the login rate-limit
counters. PostgreSQL is the source of truth for every reminder: the scheduler pushes again any
reminder that has been `queued` for longer than `REQUEUE_AFTER_SECONDS` (30 minutes,
`scheduler.py`), and the worker's `SELECT ... FOR UPDATE` and status check stop a second email
(ADR 0009, ADR 0010). After a Redis loss the queue refills by itself within about 30 minutes, and
the rate-limit counters start again from zero, which only means a few more allowed attempts within
one window (1 minute for login, 10 minutes for registration). Refresh
tokens are stateless (ADR 0006), so nothing about sessions is lost. Backing Redis up would add a
second dump with nothing worth restoring.

### Tests that run without the server
- `make ansible-test`: the playbook twice against the AMI's container, `changed=0` on the second
  run; then `sshd -t`, `sshd -T`, the file modes, `releasever`, and `systemd-analyze verify` on the
  three unit files (systemd is installed in the container for that only; it does not run).
- `make backup-test` (new; needs `make prod-local-up`): runs a copy of `backup.sh` against the local
  production stack. Two lines of the copy change (the directory and the root check), and PATH
  stand-ins answer for the instance metadata, STS and S3 (`put-object` copies the file into a local
  directory and checks the arguments). It checks the dated key, the SHA-256, the archive, that the
  log has no secret, account ID or bucket, that a failed upload fails the script and leaves no
  temporary file, and it restores the dump into a throwaway PostgreSQL with no network and compares
  the row counts with the logged ones.
- `make prod-local-check` gained three checks: Caddy's UID is 10002, its `CapEff` is 0, and the
  volume belongs to 10002.

## Options considered
- **SSH settings by editing `sshd_config` with `lineinfile`**: edits a file the package owns, and the
  first-value-wins rule makes an edited line lose to a drop-in. The drop-in is one owned file.
- **`dnf-automatic-install.timer`** instead of `apply_updates = yes`: the same result; one setting
  in one file is easier to read.
- **Keeping the release lock and updating by hand** (`dnf upgrade --releasever=...`): exact
  versions, but no automatic security updates at all, which SEC-15 requires.
- **Automatic reboot** (a timer running `dnf needs-restarting -r || reboot`): fully patched kernels,
  but unattended downtime; rejected by the owner.
- **Caddy capability `NET_BIND_SERVICE`**: not needed (see above), so not added.
- **An Ansible task that changes the owner of the volume directory under `/var/lib/docker`**: works
  only on the server, not in the local test, and reaches into Docker's own files.
- **Plain SQL dump piped to gzip**: works, but the custom format is compressed already, can be
  listed (`pg_restore --list`, used as the check) and restored table by table.
- **Streaming the dump to `aws s3 cp -`**: no temporary file, but a multipart upload that fails
  halfway needs `s3:AbortMultipartUpload`, which the role does not have, and there is no point to
  check the file before it leaves.
- **A notification on failure (`OnFailure=` plus SES or SNS)**: a new permission or service; left out.

## Consequences
- SEC-15 is met by code; P4-AC-01 still holds (`changed=0` in the container).
- **Package versions now move by themselves.** Docker (25.0.18 today, the same in `latest`), glibc,
  OpenSSH and the kernel can change with a security advisory. `docs/versions.md` records what was
  installed first; `rpm -q` on the server shows what runs now. A Docker update restarts the daemon:
  the containers have `restart: unless-stopped` and come back by themselves.
- A kernel fix waits for the next start of the instance.
- ADR 0022's note that Caddy can still reach the instance metadata service stands: blocking
  `169.254.169.254` for its network needs a host firewall rule next to Docker's own rules, which
  this PR does not add (left to the Phase 6 security review).
- With `Persistent=true` and a stopped-at-night instance, a backup runs a minute or two after each
  boot. The RPO is therefore "since the last time the server ran a backup", at most one day while
  the server runs (measured in the restore drill, `docs/runbooks/restore.md`).
- The restore needs read access to the bucket, which the instance role does not have: it is done
  from the owner's IAM user, outside the server.
- A destroy of `envs/prod` still deletes every backup (`force_destroy`, ADR 0019).
- The Caddy image is pinned twice in `deploy/prod/docker-compose.yml` (`caddy` and
  `caddy-volumes`). A Dependabot pull request that bumps Caddy must change both lines; a reviewer
  checks that they stay equal.
- What only the real server can prove: the sshd reload keeping the session, a password login being
  refused, dnf-automatic installing updates, the timer firing (also after a boot), and the upload
  through the instance role and the bucket policy. The owner checks these with
  `docs/runbooks/server-hardening-backup.md`.
