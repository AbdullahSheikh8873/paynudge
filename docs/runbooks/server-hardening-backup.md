# Runbook: apply the hardening and the nightly backup to the server (Phase 4 PR 5)

Who: the owner, in WSL, from the repository root, signed in to AWS as in
[terraform-prod-environment.md](terraform-prod-environment.md). The agent never runs these
commands. Why: [ADR 0024](../adr/0024-server-hardening-and-database-backups.md).

What changes on the server: sshd accepts keys only (no password, no root login); dnf installs
security updates every day from the newest Amazon Linux release; Caddy runs as UID 10002 with no
capability; `/opt/paynudge/backup.sh` uploads a database dump to S3 every night.

**The repository is public.** Some commands print the Elastic IP, the bucket name or the account
ID. Keep raw output in `~/paynudge-evidence`; redact before anything goes into `docs/evidence/`.

**Do not paste AWS CLI errors anywhere**: they can name the bucket, and so the account ID. The
`aws` commands below keep their errors off the screen and print only `AWS call failed`. Run the
command again first (a dropped connection is enough to cause it). To see the reason, run it once
without `2>/dev/null`, and keep that output on your screen.

## 0. Before you start

```bash
git switch main && git pull
TF="terraform -chdir=infra/terraform/envs/prod"
INSTANCE_ID="$($TF output -raw instance_id)"
IP="$($TF output -raw elastic_ip)"
HOST="$($TF output -raw site_hostname)"
BUCKET="$($TF output -raw backup_bucket_name)"
KEY=~/.ssh/CHANGE_ME   # the private key of var.ssh_public_key
```

Start the instance ([first-deploy.md](first-deploy.md) step 1) and check the site answers:
`curl -sS "https://$HOST/healthz"`.

## 1. Keep a safety session open

In a **second terminal**, log in and leave it open until step 4 is done:

```bash
ssh -i ~/.ssh/CHANGE_ME ec2-user@<the Elastic IP>
```

sshd is reloaded, not restarted, so this session survives; if a new login failed, you would repair
the server from here (see "Undo" at the end). Session Manager is the second way in (no port needed).

The settings sshd uses now, for comparison afterwards:

```bash
ssh -i "$KEY" ec2-user@"$IP" "sudo sshd -T | grep -E '^(permitrootlogin|passwordauthentication|kbdinteractiveauthentication|authenticationmethods|x11forwarding) '"
```

## 2. Run the playbook, twice (P4-AC-01)

```bash
make ansible-apply 2>&1 | tee ~/paynudge-evidence/p4-pr5-ansible-run1.raw.txt
make ansible-apply 2>&1 | tee ~/paynudge-evidence/p4-pr5-ansible-run2.raw.txt
```

The first run reports changes: the sshd drop-in (then the handlers "Check the whole sshd
configuration" and "Reload sshd"), dnf-automatic and its settings, `/etc/dnf/vars/releasever`, the
Compose file (then "Apply the new Compose file": `caddy-volumes` hands the two volumes to UID
10002 and Caddy is recreated, keeping its certificate), `backup.sh` and the two backup units.
The task "Check the settings sshd really uses" must be `ok` for all seven items. The second run must
end with `changed=0 unreachable=0 failed=0`.

## 3. SSH: keys only (SEC-15)

From your machine, in a **new** connection (the safety session stays open):

```bash
ssh -i "$KEY" ec2-user@"$IP" "echo key login works"
ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password,keyboard-interactive \
  ec2-user@"$IP" true   # expected: Permission denied (publickey).
ssh -i "$KEY" root@"$IP" true   # expected: Permission denied (publickey).
ssh -i "$KEY" ec2-user@"$IP" "sudo sshd -T | grep -E '^(permitrootlogin|passwordauthentication|kbdinteractiveauthentication|authenticationmethods|x11forwarding) '"
```

Expected from the last command: `permitrootlogin no`, `passwordauthentication no`,
`kbdinteractiveauthentication no`, `authenticationmethods publickey`, `x11forwarding no`. The
second line proves the server does not even offer a password prompt. Now you may close the safety
session.

## 4. Caddy as non-root, same certificate

```bash
ssh -i "$KEY" ec2-user@"$IP" "sudo docker compose --project-directory /opt/paynudge ps --all --format '{{.Name}}  {{.Status}}'"
ssh -i "$KEY" ec2-user@"$IP" "sudo docker exec paynudge-caddy-1 sh -c 'id; grep CapEff /proc/1/status'"
echo | openssl s_client -connect "$HOST:443" -servername "$HOST" 2>/dev/null | openssl x509 -noout -issuer -dates
curl -sS "https://$HOST/healthz"
ssh -i "$KEY" ec2-user@"$IP" "sudo docker compose --project-directory /opt/paynudge logs --since 15m caddy | grep -iE 'obtain|error|permission' || echo 'no certificate request, no error'"
```

Expected: `paynudge-caddy-volumes-1 Exited (0)`, every other container `healthy` (migrations
`Exited (0)`); `uid=10002 gid=10002`; `CapEff: 0000000000000000`; the same Let's Encrypt issuer and
`notBefore` date as before the change (the certificate was kept, not requested again);
`{"status":"ok"}`; no `permission denied` in Caddy's log.

## 5. Security updates (SEC-15)

```bash
ssh -i "$KEY" ec2-user@"$IP" "cat /etc/dnf/vars/releasever; systemctl list-timers dnf-automatic.timer paynudge-backup.timer --no-pager"
```

Expected: `latest`, and both timers with a `NEXT` time (dnf-automatic around 06:00 UTC, the backup
at about 19:00 UTC).

Run it once now, while you watch, instead of waiting for 06:00 UTC (a few minutes; the first run
installs every security update released since the AMI):

```bash
ssh -i "$KEY" ec2-user@"$IP" "sudo systemctl start dnf-automatic.service"
```

**This command may end early with `D-Bus connection terminated`.** The first run can update `dbus`,
which cuts the connection `systemctl` is waiting on. The update itself goes on in the background:
**do not start it again**. In both cases, wait until the service has finished, then read its journal:

```bash
ssh -i "$KEY" ec2-user@"$IP" 'until s="$(systemctl is-active dnf-automatic.service)"; [ "$s" = inactive ] || [ "$s" = failed ]; do sleep 10; done; echo "dnf-automatic: $s"'
ssh -i "$KEY" ec2-user@"$IP" "sudo journalctl -u dnf-automatic --no-pager --output cat -n 40"
```

`systemctl is-active` says `activating` while the update runs and `inactive` when it has finished;
`failed` means the journal shows an error. Then check the result:

```bash
ssh -i "$KEY" ec2-user@"$IP" "sudo dnf -q updateinfo list --security --available | head; sudo dnf needs-restarting -r; rpm -q docker kernel6.18 openssh-server"
curl -sS "https://$HOST/healthz"
```

The journal lists the installed packages. `updateinfo list` should now be empty. The kernel package
is `kernel6.18`, not `kernel`: Amazon Linux 2023 names it after the kernel line of the AMI. If a
Docker, containerd or runc update restarted the daemon, the containers came back by themselves
(`restart: unless-stopped`).

**No automatic reboot.** If `needs-restarting -r` says "Reboot is required", reboot now; this is
also a new check of P4-AC-04 with the hardened server:

```bash
ssh -i "$KEY" ec2-user@"$IP" "sudo reboot"
sleep 90
ssh -i "$KEY" ec2-user@"$IP" "uname -r; systemctl is-active paynudge; sudo docker ps --format 'table {{.Names}}\t{{.Status}}'"
curl -sS "https://$HOST/healthz"
```

## 6. The first backup

```bash
ssh -i "$KEY" ec2-user@"$IP" "sudo systemctl start paynudge-backup; systemctl is-failed paynudge-backup; sudo journalctl -u paynudge-backup --no-pager --output cat -n 5"
```

`systemctl start` waits until the backup is done. Expected: `inactive` (not `failed`), then
`backup: row counts: alembic_version=1 clients=... users=...` and
`backup: uploaded postgres/YYYY/MM/DD/paynudge-<UTC time>.dump (<bytes> bytes, sha256 <hex>) in <n> s`.
No password, account ID or bucket name appears.

The object is in S3, with a dated key (P6-AC-01), seen with **your** user:

```bash
aws s3api list-objects-v2 --region ap-southeast-1 --bucket "$BUCKET" --prefix postgres/ \
  --query 'Contents[].[Key, LastModified, Size]' --output table 2>/dev/null || echo "AWS call failed"
```

The instance role can upload but not list, read or delete (ADR 0019). Each of these must answer
`AccessDenied` (the delete targets a key that does not exist, so nothing is at risk):

```bash
ssh -i "$KEY" ec2-user@"$IP" 'B="paynudge-backups-$(aws sts get-caller-identity --query Account --output text 2>/dev/null)"
  aws s3api list-objects-v2 --bucket "$B" --max-items 1 >/dev/null 2>/tmp/e || grep -o AccessDenied /tmp/e
  aws s3api get-object --bucket "$B" --key postgres/no-such-object /tmp/x >/dev/null 2>/tmp/e || grep -o AccessDenied /tmp/e
  aws s3api delete-object --bucket "$B" --key postgres/no-such-object >/dev/null 2>/tmp/e || grep -o AccessDenied /tmp/e
  rm -f /tmp/e /tmp/x'
```

Expected: `AccessDenied` three times. Only that word is printed; the full errors, which name the
bucket and the role, stay in a temporary file that the last line deletes.

## 7. Evidence

Copy into `docs/evidence/p4/`, redacted (the playbook output names the host `paynudge-prod`; check
anyway): the second playbook run (`changed=0`), the step 3 output, the step 4 `id`/`CapEff` lines,
the step 5 timer list, the step 6 journal lines and the three `AccessDenied` lines. Cover the
bucket name (account ID) and the IP in anything you keep. The first backup (step 6) goes into
`docs/evidence/p6/`. Results of the run on 21 and 22 December 2026:
[p4-pr5-hardening-redacted.txt](../evidence/p4/p4-pr5-hardening-redacted.txt) and
[p6-first-backup-redacted.txt](../evidence/p6/p6-first-backup-redacted.txt).

## 8. Stop the instance

[first-deploy.md](first-deploy.md) step 8. At the next start, if a 19:00 UTC run was missed, the
backup runs by itself once the stack is up (`Persistent=true`), up to 10 minutes later
(`RandomizedDelaySec`). If no run was missed, nothing happens before the next 19:00 UTC.

To check that the timer fired by itself, do not start a backup by hand in that session, then:

```bash
ssh -i "$KEY" ec2-user@"$IP" "uptime -s; systemctl show paynudge-backup.timer -p LastTriggerUSec; systemctl show paynudge-backup.service -p ExecMainStartTimestamp -p Result; sudo journalctl -u paynudge-backup -b --no-pager --output cat"
```

Expected: `LastTriggerUSec` and `ExecMainStartTimestamp` are close together and later than the boot
time, `Result=success`, and the journal has a new `backup: uploaded` line. Checked on 2026-12-23, two nights:
[p6-backup-timer-check.md](../evidence/p6/p6-backup-timer-check.md).

## Backup failed

```bash
ssh -i "$KEY" ec2-user@"$IP" "systemctl --failed --no-pager; sudo journalctl -u paynudge-backup --no-pager --output cat -n 30"
```

This journal can contain an AWS error with the bucket name or the account ID: do not paste it. The
last `backup: ERROR:` line names the step:

| Message | Cause and fix |
|---|---|
| `no release is deployed yet` | `.env` is missing: deploy first (`deploy.sh`). The unit is normally skipped in that case |
| `cannot reach the instance metadata service` / `cannot use the instance role` | IMDS or the instance profile: on the server, `aws sts get-caller-identity >/dev/null 2>&1; echo $?` (`0`: the role works) |
| `PostgreSQL is not accepting connections` | the stack is not up: `systemctl status paynudge`, then `sudo systemctl reload-or-restart paynudge` |
| `pg_dump failed` / `the dump is empty` / `not a readable pg_dump archive` | PostgreSQL's log: `sudo docker compose --project-directory /opt/paynudge logs --tail 50 postgres`; disk space: `df -h /` |
| `uploading ... failed` | the AWS error just above it: `AccessDenied` is the role or the bucket policy, `PreconditionFailed` means the key already existed (two runs in the same second) |

After the fix: `sudo systemctl start paynudge-backup` (a successful run also clears the failed
state). Nothing partial was uploaded, and older backups are untouched.

## Undo

- **sshd** (from the safety session, or Session Manager):
  `sudo rm /etc/ssh/sshd_config.d/00-paynudge.conf && sudo sshd -t && sudo systemctl reload sshd`,
  then remove the role from the playbook before the next run.
- **Updates**: `sudo systemctl disable --now dnf-automatic.timer`; to go back to the locked release,
  `sudo rm /etc/dnf/vars/releasever` (packages already updated stay updated).
- **Caddy back to root**: the volumes now belong to 10002 with 0700 directories, which a root Caddy
  without capabilities cannot read. Hand them back first, then deploy the old Compose file:
  `sudo docker run --rm -v paynudge_caddy_data:/data -v paynudge_caddy_config:/config --entrypoint chown caddy:2.11.9-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0 -R 0:0 /data /config`.
- **Backups**: `sudo systemctl disable --now paynudge-backup.timer`. Uploaded dumps expire after 30
  days by themselves.
