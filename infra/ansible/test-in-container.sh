#!/usr/bin/env bash
# `make ansible-test`: run the playbook twice against a throw-away Amazon Linux 2023 container of
# the same release as the server's AMI (2023.12.20261204), and require changed=0 the second time.
# It checks the package names, the Compose download and checksum, the user, files, modes, the
# unit files, and the sshd settings with `sshd -t` and `sshd -T` (ADR 0024). It cannot check what
# needs systemd, a running Docker daemon or swap, nor reload sshd
# (paynudge_container_test=true skips those). Local only: never against the server, no AWS.
set -euo pipefail

image="amazonlinux:2023.12.20261204.0@sha256:386e13524bda53c8d004bb94298afa46ed683b5af2ffbda75f73912de14d6fb9"
name="paynudge-ansible-test"
dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
out="$(mktemp -d)"
trap 'docker rm --force "$name" >/dev/null 2>&1 || true; rm -rf "$out"' EXIT

docker rm --force "$name" >/dev/null 2>&1 || true
docker run --detach --name "$name" "$image" sleep infinity >/dev/null
# The AMI has the SSH server and its host keys; the container image has neither. Without host keys
# `sshd -t` and `sshd -T` fail, so the hardening role could not be checked here. systemd is
# installed only for `systemd-analyze verify` on the unit files; it does not run.
docker exec "$name" sh -c 'dnf -q -y install openssh-server systemd >/dev/null && ssh-keygen -A >/dev/null'

run() {
  ANSIBLE_CONFIG="$dir/ansible.cfg" ansible-playbook "$dir/playbook.yml" \
    --inventory "$name," --connection community.docker.docker \
    --extra-vars '{"paynudge_container_test": true, "ansible_become": false, "swap_size_mb": 16}'
}

echo "== first run"
run | tee "$out/first.txt" | tail -n 4
echo "== second run (must report changed=0)"
run | tee "$out/second.txt" | tail -n 4
if ! grep -Eq "changed=0 +unreachable=0 +failed=0" "$out/second.txt"; then
  echo "ansible-test: FAILED, the second run changed something:" >&2
  grep -E "^changed:" "$out/second.txt" >&2 || true
  exit 1
fi

echo "== result in the container"
docker exec "$name" sh -c '
  rpm -q docker
  docker compose version
  id paynudge
  command -v flock  # deploy.sh needs it (ADR 0025)
  stat -c "%a %U:%G %n" /opt/paynudge /opt/paynudge/docker-compose.yml /opt/paynudge/Caddyfile \
    /opt/paynudge/deploy.sh /etc/docker/daemon.json /swapfile /etc/systemd/system/paynudge.service
  grep swapfile /etc/fstab
  stat -c "%a %U:%G %n" /etc/ssh/sshd_config.d/00-paynudge.conf /etc/dnf/automatic.conf /etc/dnf/vars/releasever
  sshd -t && echo "sshd -t: OK"
  sshd -T | grep -E "^(permitrootlogin|passwordauthentication|kbdinteractiveauthentication|authenticationmethods) "
  echo "releasever: $(cat /etc/dnf/vars/releasever)"
  rpm -q dnf-automatic dnf-plugins-core
  dnf needs-restarting --help >/dev/null && echo "dnf needs-restarting: available"
  stat -c "%a %U:%G %n" /opt/paynudge/backup.sh /etc/systemd/system/paynudge-backup.service \
    /etc/systemd/system/paynudge-backup.timer
  systemd-analyze verify /etc/systemd/system/paynudge.service \
    /etc/systemd/system/paynudge-backup.service /etc/systemd/system/paynudge-backup.timer \
    && echo "systemd-analyze verify: OK"
  systemd-analyze calendar "$(sed -n "s/^OnCalendar=//p" /etc/systemd/system/paynudge-backup.timer)" \
    | grep -E "Normalized|Next elapse"
'
echo "ansible-test: OK (second run changed=0)"
