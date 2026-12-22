# Runbook: restore the database from a backup

Who: the owner, in WSL, from the repository root, signed in to AWS with **your own IAM user** as in
[terraform-prod-environment.md](terraform-prod-environment.md) (`AWS_PROFILE` after `aws login`).
The instance role can only upload backups (no list, read or delete, ADR 0019), so a restore
never runs with the server's identity. Your user needs `s3:ListBucket` on the backup bucket and
`s3:GetObject` on its objects. Why the backups look like this:
[ADR 0024](../adr/0024-server-hardening-and-database-backups.md).

- **Part A, the restore drill** (Phase 6, P6-AC-02, NFR-08): restore the newest backup into a
  throwaway PostgreSQL on your machine, compare the row counts, time it. Production is not touched.
- **Part B, a real restore** onto the server, when the live database is lost or damaged.

**A dump holds personal data** (client names and email addresses, password hashes). Keep it in
`~/paynudge-restore` (outside the repository, mode `0700`), never in `docs/evidence/`, and delete it
at the end. The bucket name contains the account ID: keep it in your shell, do not paste it.

**Do not paste AWS CLI errors anywhere**: they can name the bucket, and so the account ID. The
`aws` commands below therefore send their errors to `/dev/null` and print only `AWS call failed`.
Run the command again first (a dropped connection is enough to cause it). To see the reason, run
it once without `2>/dev/null`, and keep that output on your screen.

## 0. Values (they stay in your shell only)

```bash
TF="terraform -chdir=infra/terraform/envs/prod"
BUCKET="$($TF output -raw backup_bucket_name)"
INSTANCE_ID="$($TF output -raw instance_id)"
IP="$($TF output -raw elastic_ip)"
KEY=~/.ssh/CHANGE_ME   # the private key of var.ssh_public_key
POSTGRES_IMAGE="$(sed -n 's/^ *image: \(postgres:.*\)$/\1/p' deploy/prod/docker-compose.yml)"
echo "$POSTGRES_IMAGE"   # the same version and digest as production
install -d -m 0700 ~/paynudge-restore
```

## Part A — the restore drill (timed)

Start the clock when you begin step A1: the RTO is the time from "I need the data back" to
"the data is back and checked".

```bash
T0=$(date +%s); date -u   # write this time down
```

### A1. The newest backup, and its log line

```bash
aws s3api list-objects-v2 --region ap-southeast-1 --bucket "$BUCKET" --prefix postgres/ \
  --query 'sort_by(Contents, &LastModified)[-1].[Key, LastModified, Size]' --output text \
  2>/dev/null || echo "AWS call failed"
```

Shows the key (`postgres/YYYY/MM/DD/paynudge-<UTC time>.dump`), its upload time and its size.
**If the newest object is older than the last day the server ran, the backups are failing**: see
"Backup failed" in [server-hardening-backup.md](server-hardening-backup.md).

```bash
OBJ="$(aws s3api list-objects-v2 --region ap-southeast-1 --bucket "$BUCKET" --prefix postgres/ \
  --query 'sort_by(Contents, &LastModified)[-1].Key' --output text 2>/dev/null)"
[[ $OBJ == postgres/*.dump ]] || OBJ=""   # a failed call, or no backup at all
echo "${OBJ:?no backup key, run this block again}"
```

**Stop here if this prints `OBJ: no backup key`**, and run the block again. An empty key must never
reach the next command: `grep -F ''` matches every line of the journal, so the expected counts would
be wrong. `${OBJ:?...}` in the commands below refuses to run them with an empty key.

The row counts and the SHA-256 of that backup are in the server's journal (instance running):

```bash
ssh -i "$KEY" ec2-user@"$IP" "sudo journalctl -u paynudge-backup --no-pager --output cat | grep -B1 -F '${OBJ:?no backup key, run A1 again}'"
```

Two lines: `backup: row counts: alembic_version=1 clients=... users=...` and
`backup: uploaded <key> (<bytes> bytes, sha256 <64 hex>) in <n> s`. Copy both into
`~/paynudge-restore/expected.txt`. (If the instance is stopped, start it with
[first-deploy.md](first-deploy.md) step 1, or skip the comparison and note it.)

### A2. Download and check

```bash
aws s3api get-object --region ap-southeast-1 --bucket "$BUCKET" --key "${OBJ:?no backup key, run A1 again}" \
  --checksum-mode ENABLED ~/paynudge-restore/backup.dump --query '[ContentLength, ChecksumSHA256]' --output text \
  2>/dev/null || echo "AWS call failed"
sha256sum ~/paynudge-restore/backup.dump   # must equal the sha256 in the "uploaded" log line
head -c 5 ~/paynudge-restore/backup.dump; echo   # PGDMP: a custom-format pg_dump archive
```

`--checksum-mode ENABLED` makes the CLI check the download against the SHA-256 that S3 stored at
upload; the `sha256sum` line checks it against what the server logged.

### A3. Restore into a throwaway PostgreSQL

No network and trust authentication: nothing can reach the container, so it needs no password.

```bash
docker run --detach --name paynudge-restore --network none \
  --env POSTGRES_USER=paynudge --env POSTGRES_DB=paynudge --env POSTGRES_HOST_AUTH_METHOD=trust \
  "$POSTGRES_IMAGE"
until docker logs paynudge-restore 2>&1 | grep -q 'PostgreSQL init process complete' \
  && docker exec paynudge-restore pg_isready --quiet --username=paynudge; do sleep 1; done
time docker exec -i paynudge-restore pg_restore --username=paynudge --dbname=paynudge \
  --no-owner --exit-on-error < ~/paynudge-restore/backup.dump
```

`pg_restore` prints nothing on success; `time` shows how long it took.

### A4. Compare the row counts

```bash
docker exec -i paynudge-restore psql --username=paynudge --dbname=paynudge --no-psqlrc --quiet \
  --tuples-only --no-align --field-separator='=' <<'SQL' | tr '\n' ' '; echo
SELECT table_name,
       (xpath('/row/n/text()',
              query_to_xml(format('SELECT count(*) AS n FROM %I.%I', table_schema, table_name),
                           false, true, '')))[1]::text
FROM information_schema.tables
WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
ORDER BY table_name;
SQL
```

The line must equal the `row counts:` line of A1, table by table. backup.sh counts just before the
dump, so on a quiet night they are equal. A small difference in `reminders` or `invoices` means a
write happened in between (the 15-minute scheduler); a missing table or a big difference is a
failed drill. A spot check:

```bash
docker exec paynudge-restore psql --username=paynudge --dbname=paynudge -c \
  "SELECT number, status, total_cents, currency FROM invoices ORDER BY created_at DESC LIMIT 3"
```

Stop the clock:

```bash
echo "RTO (drill): $(( $(date +%s) - T0 )) s"; date -u
```

### A5. Clean up

```bash
docker rm --force paynudge-restore
rm -f ~/paynudge-restore/backup.dump
```

### A6. Record the result (P6-AC-02)

The values below were measured by the owner in the drill of 2026-12-21. After a new drill, replace
them and commit the change. Table names and row counts may be shown; the bucket name
and any row content may not. Evidence: a redacted copy of the terminal output in
`docs/evidence/p6/` (cover the bucket name, which contains the account ID). For this drill:
[p6-restore-drill-redacted.txt](../evidence/p6/p6-restore-drill-redacted.txt), and the backup it used:
[p6-first-backup-redacted.txt](../evidence/p6/p6-first-backup-redacted.txt).

| Measure | Value |
|---|---|
| Date of the drill (UTC) | 2026-12-21 |
| Backup used (upload time, UTC) | 2026-12-21 22:21:24 |
| Dump size | 14952 bytes |
| Download + check (A2) | size, SHA-256 (from the backup log) and S3 checksum matched, header PGDMP; time not measured separately |
| Restore (`pg_restore`, A3) | 0.43 s |
| **RTO, measured** (A1 to A4) | 346 s |
| Row counts equal the logged ones | yes, all 6 tables |
| **RPO** | at most 24 hours while the server runs: one backup per night at 03:00 Singapore time, or at the next boot when the instance was stopped (ADR 0024). Measured at the drill: about 9 minutes (backup uploaded 22:21:24 UTC, drill started 22:30:13 UTC) |

## Part B — a real restore onto the server

Use when the live database is lost (a new instance after a destroy or a replace) or damaged.
The application is down from B3 to B5.

### B1. Is the stack there?

The server must be configured and deployed first: on a new instance run
[first-deploy.md](first-deploy.md) steps 1 to 5 (the SSM parameters survive a destroy, so step 2 is
skipped). `deploy.sh` starts the stack with an empty database created by the migrations.

### B2. Download and check the backup

A1 and A2 above (choose another key than the newest if the newest is already damaged data). If
the old database still exists, save it first:
`ssh -i "$KEY" ec2-user@"$IP" "sudo systemctl start paynudge-backup"`.

### B3. Copy it to the server and stop the application

```bash
scp -i "$KEY" ~/paynudge-restore/backup.dump ec2-user@"$IP":/tmp/paynudge-restore.dump
ssh -i "$KEY" ec2-user@"$IP" \
  "sudo docker compose --project-directory /opt/paynudge stop caddy web api worker scheduler"
```

PostgreSQL keeps running; nothing else can write to it now.

### B4. Restore, in one transaction

```bash
ssh -i "$KEY" ec2-user@"$IP" "sudo docker compose --project-directory /opt/paynudge exec -T postgres \
  pg_restore --username=paynudge --dbname=paynudge --clean --if-exists --no-owner \
  --single-transaction --exit-on-error < /tmp/paynudge-restore.dump"
```

`--clean --if-exists` drops each table before recreating it; `--single-transaction` means either
the whole backup is restored or nothing changes. The database password is not in the dump: the
volume keeps the one from SSM.

### B5. Start the application and check

```bash
ssh -i "$KEY" ec2-user@"$IP" "sudo systemctl reload-or-restart paynudge && rm -f /tmp/paynudge-restore.dump"
curl -sS "https://$($TF output -raw site_hostname)/healthz"   # {"status":"ok"}
rm -f ~/paynudge-restore/backup.dump
```

`reload-or-restart` runs `up --wait`: the migrations container runs first (`alembic upgrade head`,
which does nothing if the backup is from the same release), then everything else. Log in with a
known account and check the invoices list. Reminders that were due while the database was gone
are sent by the next scheduler run (every 15 minutes); Redis needs no restore (ADR 0024).
