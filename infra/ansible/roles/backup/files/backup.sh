#!/usr/bin/env bash
# Back up the PayNudge database to S3: sudo /opt/paynudge/backup.sh
# Run every night by paynudge-backup.timer; installed by Ansible (infra/ansible, ADR 0024).
# Uses only the instance role, which may upload to the backup bucket and nothing else there
# (no list, read or delete: ADR 0019).
#
#   1. Find the region (instance metadata) and the bucket name, paynudge-backups-<account ID>
#      (sts get-caller-identity), so no owner value is written in the repository.
#   2. Wait until PostgreSQL accepts connections (after a boot the stack may still be starting).
#   3. Log the row count of every table, for the restore drill (docs/runbooks/restore.md).
#   4. pg_dump in the custom format (compressed), inside the postgres container, through its local
#      socket: no password is used at all.
#   5. Check that the file is a readable dump (pg_restore --list), then upload it with a SHA-256
#      checksum, which S3 verifies, and --if-none-match '*', so an existing object is never
#      replaced.
#
# Nothing secret reaches the log: no `set -x`, and no password exists here. The script's own
# output names neither the account ID nor the bucket; an AWS CLI error message may (neither is a
# secret, and the journal stays on the server). Any failure exits non-zero, so the systemd unit is marked
# failed (systemctl --failed, journalctl -u paynudge-backup). The temporary dump is always deleted.
set -euo pipefail
umask 077

readonly APP_DIR=/opt/paynudge
readonly DB=paynudge
readonly IMDS=http://169.254.169.254/latest

log() { printf 'backup: %s\n' "$*"; }
die() { printf 'backup: ERROR: %s\n' "$*" >&2; exit 1; }

((EUID == 0)) || die "run as root: sudo $0"
[[ -f $APP_DIR/.env ]] || die "no release is deployed yet ($APP_DIR/.env is missing)"

started=$SECONDS
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

compose() { docker compose --project-directory "$APP_DIR" "$@"; }
in_postgres() { compose exec -T postgres "$@"; }

# ---- 1. Region and bucket
token="$(curl -fsS --max-time 2 -X PUT -H 'X-aws-ec2-metadata-token-ttl-seconds: 300' "$IMDS/api/token")" \
  || die "cannot reach the instance metadata service"
region="$(curl -fsS --max-time 2 -H "X-aws-ec2-metadata-token: $token" "$IMDS/meta-data/placement/region")" \
  || die "cannot read the region from the instance metadata"
account_id="$(aws sts get-caller-identity --region "$region" --query Account --output text)" \
  || die "cannot use the instance role (sts get-caller-identity failed)"
[[ $account_id =~ ^[0-9]{12}$ ]] || die "unexpected account ID format"
bucket="paynudge-backups-$account_id"

# ---- 2. PostgreSQL ready? Up to 2 minutes.
ready=false
for _ in $(seq 1 24); do
  if in_postgres pg_isready --quiet --username="$DB" --dbname="$DB" 2>/dev/null; then
    ready=true
    break
  fi
  sleep 5
done
[[ $ready == true ]] || die "PostgreSQL is not accepting connections (is the stack running? systemctl status paynudge)"

# ---- 3. Row counts, taken just before the dump. Exact for a quiet database; a write between the
# two (a registration, the 15-minute scheduler) can make a restored count differ by that write.
counts="$(in_postgres psql --username="$DB" --dbname="$DB" --no-psqlrc --quiet --tuples-only \
  --no-align --field-separator='=' --set=ON_ERROR_STOP=1 <<'SQL'
SELECT table_name,
       (xpath('/row/n/text()',
              query_to_xml(format('SELECT count(*) AS n FROM %I.%I', table_schema, table_name),
                           false, true, '')))[1]::text
FROM information_schema.tables
WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
ORDER BY table_name;
SQL
)" || die "counting the rows failed"
log "row counts: $(tr '\n' ' ' <<<"$counts")"

# ---- 4. The dump
now="$(date -u +%Y%m%dT%H%M%SZ)"
key="postgres/${now:0:4}/${now:4:2}/${now:6:2}/paynudge-$now.dump"
dump="$work/paynudge.dump"
in_postgres pg_dump --username="$DB" --dbname="$DB" --format=custom --compress=6 >"$dump" \
  || die "pg_dump failed"

# ---- 5. Check, then upload
[[ -s $dump ]] || die "the dump is empty"
in_postgres pg_restore --list <"$dump" >/dev/null || die "the dump is not a readable pg_dump archive"
size="$(stat -c %s "$dump")"
sha256="$(sha256sum "$dump" | cut -d' ' -f1)"

# One PutObject request (the role allows nothing else). The CLI sends the file's SHA-256 and S3
# refuses the upload if what arrived does not match it.
aws s3api put-object --region "$region" --bucket "$bucket" --key "$key" --body "$dump" \
  --content-type application/octet-stream --checksum-algorithm SHA256 --if-none-match '*' \
  >/dev/null || die "uploading $key failed"

# The SHA-256 in hex is checked again after a download (docs/runbooks/restore.md).
log "uploaded $key ($size bytes, sha256 $sha256) in $((SECONDS - started)) s"
