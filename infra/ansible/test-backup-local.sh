#!/usr/bin/env bash
# `make backup-test`: run backup.sh against the local production stack (`make prod-local-up`),
# with stand-ins for what only the server has. Local only: no AWS, nothing leaves the machine.
#
# What it proves: the dump through the postgres container, the readiness wait, the row counts,
# the archive check, the dated key, the arguments of the upload, the SHA-256 in the log, that a
# failed upload fails the script and leaves no temporary file, and that the uploaded file restores
# into a throwaway PostgreSQL with the logged row counts (docs/runbooks/restore.md, step 3).
# What it cannot prove: the instance role, the bucket policy and S3 itself (the server's first
# run, docs/runbooks/server-hardening-backup.md).
#
# How: a copy of backup.sh with two changes (APP_DIR points to a temporary directory, and the root
# check is removed), and PATH stand-ins for three commands:
#   curl    answers the two instance metadata requests;
#   aws     sts returns a fake account ID; s3api put-object copies --body into a local "bucket";
#   docker  `compose --project-directory APP_DIR` becomes the local test project; the rest is real.
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
project=paynudge-prodtest
postgres_image="$(sed -n 's/^ *image: \(postgres:.*\)$/\1/p' "$repo/deploy/prod/docker-compose.yml")"
t="$(mktemp -d)"
trap 'docker rm --force paynudge-restore-test >/dev/null 2>&1 || true; rm -rf "$t"' EXIT

docker ps --format '{{.Names}}' | grep -qx "$project-postgres-1" \
  || { echo "backup-test: start the local production stack first (make prod-local-up)" >&2; exit 1; }

mkdir -p "$t/bin" "$t/app" "$t/bucket" "$t/tmp"
touch "$t/app/.env"
sed -e "s|^readonly APP_DIR=.*|readonly APP_DIR=$t/app|" \
  -e '/^((EUID == 0))/d' \
  "$repo/infra/ansible/roles/backup/files/backup.sh" >"$t/backup.sh"
grep -q "APP_DIR=$t/app" "$t/backup.sh" || { echo "backup-test: could not adapt the copy" >&2; exit 1; }

cat >"$t/bin/curl" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *api/token*) printf 'test-token' ;;
  *placement/region*) printf 'ap-southeast-1' ;;
  *) echo "curl stand-in: unexpected call: $*" >&2; exit 1 ;;
esac
EOF

cat >"$t/bin/aws" <<EOF
#!/usr/bin/env bash
bucket_root="$t/bucket"
EOF
cat >>"$t/bin/aws" <<'EOF'
case "$1 $2" in
  "sts get-caller-identity") echo 000000000000 ;;
  "s3api put-object")
    [[ -n ${FAIL_UPLOAD:-} ]] && { echo "An error occurred (AccessDenied) when calling the PutObject operation" >&2; exit 254; }
    shift 2
    while (($#)); do
      case "$1" in
        --bucket) bucket=$2; shift 2 ;;
        --key) key=$2; shift 2 ;;
        --body) body=$2; shift 2 ;;
        --if-none-match) inm=$2; shift 2 ;;
        --checksum-algorithm) algo=$2; shift 2 ;;
        --region | --content-type) shift 2 ;;
        *) echo "aws stand-in: unexpected argument $1" >&2; exit 1 ;;
      esac
    done
    [[ $inm == '*' && $algo == SHA256 && $bucket == paynudge-backups-000000000000 ]] \
      || { echo "aws stand-in: wrong upload arguments" >&2; exit 1; }
    dest="$bucket_root/$bucket/$key"
    [[ -e $dest ]] && { echo "An error occurred (PreconditionFailed)" >&2; exit 254; }
    mkdir -p "$(dirname "$dest")" && cp "$body" "$dest"
    echo '{"ETag": "\"test\""}' ;;
  *) echo "aws stand-in: unexpected call: $*" >&2; exit 1 ;;
esac
EOF

real_docker="$(command -v docker)"
cat >"$t/bin/docker" <<EOF
#!/usr/bin/env bash
if [[ "\$1 \$2 \$3" == "compose --project-directory $t/app" ]]; then
  shift 3
  exec "$real_docker" compose --project-name $project --env-file "$repo/deploy/prod/.env.local-test" \\
    --file "$repo/deploy/prod/docker-compose.yml" --file "$repo/deploy/prod/compose.local-test.yml" "\$@"
fi
exec "$real_docker" "\$@"
EOF
chmod +x "$t/bin/"*

failures=0
pass() { printf 'PASS  %s\n' "$1"; }
fail() { printf 'FAIL  %s\n' "$1"; failures=$((failures + 1)); }
# check DESCRIPTION COMMAND [ARGS...]: PASS if the command succeeds. No eval.
check() { local what=$1; shift; if "$@"; then pass "$what"; else fail "$what"; fi; }
not() { ! "$@"; }
empty_dir() { [[ -z "$(ls -A "$1")" ]]; }
matches() { [[ $1 =~ $2 ]]; }
has_sha256() { [[ -n $1 && "$(sha256sum "$1" | cut -d' ' -f1)" == "$2" ]]; }

echo "== 1. a backup"
if PATH="$t/bin:$PATH" TMPDIR="$t/tmp" bash "$t/backup.sh" >"$t/out.txt" 2>&1; then pass "backup.sh exits 0"; else fail "backup.sh exits 0"; fi
sed 's/^/      /' "$t/out.txt"
dump="$(find "$t/bucket" -name '*.dump' | head -1)"
key="${dump#"$t/bucket/paynudge-backups-000000000000/"}"
key_re='^postgres/[0-9]{4}/[0-9]{2}/[0-9]{2}/paynudge-[0-9]{8}T[0-9]{6}Z\.dump$'
check "dated key: '$key'" matches "$key" "$key_re"
logged_sha="$(sed -n 's/.*sha256 \([0-9a-f]\{64\}\).*/\1/p' "$t/out.txt")"
check "the uploaded file has the SHA-256 in the log" has_sha256 "$dump" "$logged_sha"
check "custom-format pg_dump archive (PGDMP header)" [ "$(head -c 5 "$dump")" = PGDMP ]
check "row counts logged" grep -Eq 'row counts: .*users=[0-9]+' "$t/out.txt"
check "the log names no password, account ID or bucket" \
  not grep -Eiq 'password|secret|000000000000|paynudge-backups' "$t/out.txt"
check "no temporary file left" empty_dir "$t/tmp"

echo "== 2. a failed upload"
if PATH="$t/bin:$PATH" TMPDIR="$t/tmp" FAIL_UPLOAD=1 bash "$t/backup.sh" >"$t/fail.txt" 2>&1; then
  fail "backup.sh fails when the upload fails"
else
  pass "backup.sh fails when the upload fails (exit $?): $(grep ERROR "$t/fail.txt")"
fi
check "no temporary file left after the failure" empty_dir "$t/tmp"

echo "== 3. restore into a throwaway PostgreSQL (restore.md, step 3)"
# No network and trust authentication: nothing can reach it, so it needs no password.
docker run --detach --name paynudge-restore-test --network none \
  --env POSTGRES_USER=paynudge --env POSTGRES_DB=paynudge --env POSTGRES_HOST_AUTH_METHOD=trust \
  "$postgres_image" >/dev/null
# The image starts a temporary server for its first initialisation, then the real one.
for _ in $(seq 1 60); do
  docker logs paynudge-restore-test 2>&1 | grep -q 'PostgreSQL init process complete' \
    && docker exec paynudge-restore-test pg_isready --quiet --username=paynudge --dbname=paynudge 2>/dev/null \
    && break
  sleep 1
done
started=$SECONDS
if docker exec -i paynudge-restore-test pg_restore --username=paynudge --dbname=paynudge \
  --no-owner --exit-on-error <"$dump"; then
  pass "pg_restore exits 0 in $((SECONDS - started)) s"
else
  fail "pg_restore"
fi
restored="$(docker exec -i paynudge-restore-test psql --username=paynudge --dbname=paynudge --no-psqlrc \
  --quiet --tuples-only --no-align --field-separator='=' <<'SQL' | tr '\n' ' '
SELECT table_name,
       (xpath('/row/n/text()',
              query_to_xml(format('SELECT count(*) AS n FROM %I.%I', table_schema, table_name),
                           false, true, '')))[1]::text
FROM information_schema.tables
WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
ORDER BY table_name;
SQL
)"
logged="$(sed -n 's/.*row counts: //p' "$t/out.txt")"
check "the restored database has tables" [ -n "$restored" ]
check "restored row counts equal the logged ones: restored '$restored', logged '$logged'" \
  [ "$restored" = "$logged" ]

echo
if ((failures > 0)); then echo "backup-test: $failures check(s) FAILED" >&2; exit 1; fi
echo "backup-test: all checks passed"
