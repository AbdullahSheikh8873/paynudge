# Runbook: configure the server and deploy the first release (Phase 4)

Who: the owner, in WSL, from the repository root, signed in to AWS as in
[terraform-prod-environment.md](terraform-prod-environment.md) (`AWS_PROFILE` after `aws login`).
The agent never runs these commands. Why it works this way:
[ADR 0023](../adr/0023-ansible-server-setup-and-deploy-script.md).

**The repository is public.** Commands below print the Elastic IP, the sslip.io name (it contains
the IP) and sometimes the account ID. Keep raw output in `~/paynudge-evidence` (outside the
repository); redact before anything goes into `docs/evidence/`. Never run `docker compose config`
on the server: it prints every secret.

## 0. Before you start

- `envs/prod` is applied and the SES identities are verified (terraform-prod-environment.md).
- A release run on `main` is green, so its images are in ECR. This is the SHA you deploy:

```bash
SHA="$(gh run list --workflow release.yml --branch main --status success --limit 1 --json headSha --jq '.[0].headSha')"
echo "$SHA"   # 40 hex characters; public, safe to show
```

- Values used below (they stay in your shell only):

```bash
TF="terraform -chdir=infra/terraform/envs/prod"
INSTANCE_ID="$($TF output -raw instance_id)"
IP="$($TF output -raw elastic_ip)"
HOST="$($TF output -raw site_hostname)"
KEY=~/.ssh/CHANGE_ME   # the private key of var.ssh_public_key
```

## 1. Start the instance

```bash
aws ec2 start-instances --region ap-southeast-1 --instance-ids "$INSTANCE_ID" \
  --query 'StartingInstances[0].CurrentState.Name' --output text
aws ec2 wait instance-status-ok --region ap-southeast-1 --instance-ids "$INSTANCE_ID"
```

Billing for compute starts now (about 0.026 USD an hour, ADR 0019). Step 8 stops it again.

## 2. Create the three SSM parameters (once)

The two secrets are generated inside the command and never printed or saved in the shell history
(the history keeps `$(openssl rand -hex 32)`, not its result). No `--overwrite`: running a line a
second time fails instead of replacing a value.

```bash
aws ssm put-parameter --region ap-southeast-1 --type SecureString \
  --name /paynudge/prod/POSTGRES_PASSWORD --value "$(openssl rand -hex 32)" --query Version --output text
aws ssm put-parameter --region ap-southeast-1 --type SecureString \
  --name /paynudge/prod/JWT_SECRET --value "$(openssl rand -hex 32)" --query Version --output text
read -r -p 'Sender, for example PayNudge <an address verified in SES>: ' EMAIL_FROM
aws ssm put-parameter --region ap-southeast-1 --type SecureString \
  --name /paynudge/prod/EMAIL_FROM --value "$EMAIL_FROM" --query Version --output text
unset EMAIL_FROM
```

Each command prints `1`. Check the names and types, without values:

```bash
aws ssm get-parameters-by-path --region ap-southeast-1 --path /paynudge/prod \
  --query 'Parameters[].[Name,Type,Version]' --output table
```

- **Never change `POSTGRES_PASSWORD` after the first deployment**: the database volume keeps the
  first password, and the API could no longer log in.
- The parameters are not Terraform resources: `terraform destroy` leaves them, and they are free.
  Delete them by hand only when the project ends (`aws ssm delete-parameters --names ...`).

## 3. Inventory and the first SSH connection

```bash
cp infra/ansible/inventory.example.yml infra/ansible/inventory.yml   # ignored by Git
echo "$IP"   # put it in ansible_host; put the key path in ansible_ssh_private_key_file
```

Optional, recommended: compare the host key with the one the instance printed at its first boot.

```bash
aws ec2 get-console-output --region ap-southeast-1 --instance-id "$INSTANCE_ID" --latest --output text \
  | sed -n '/BEGIN SSH HOST KEY FINGERPRINTS/,/END SSH HOST KEY FINGERPRINTS/p'
ssh -i "$KEY" ec2-user@"$IP" true   # answer "yes" only if the ED25519 fingerprint matches
```

If SSH times out, your home IP has probably changed: update `ssh_allowed_cidr` in
`terraform.tfvars`, plan and apply (terraform-prod-environment.md). Session Manager keeps working.

## 4. Run the playbook, twice (P4-AC-01)

```bash
make ansible-apply
make ansible-apply 2>&1 | tee ~/paynudge-evidence/p4-ansible-second-run.raw.txt
```

The second run must end with `changed=0 unreachable=0 failed=0`. Ansible's output names the host
`paynudge-prod`, not the IP; check the file anyway before copying it into `docs/evidence/p4/`.

What it installs (ADR 0023): Docker 25 from Amazon Linux, the Compose plugin 2.40.3 (checksum
verified), Docker log rotation, 2 GB of swap, the user `paynudge`, `/opt/paynudge` with the Compose
file, the Caddyfile and `deploy.sh`, and `paynudge.service` (enabled; it starts once `.env` exists).

## 5. First deployment

```bash
ssh -i "$KEY" ec2-user@"$IP" "sudo /opt/paynudge/deploy.sh $SHA"
```

Expected, in about one to three minutes (the first pull is about 1 GB):

```
deploy: region ap-southeast-1, release <SHA>
deploy: read 3 parameters from /paynudge/prod
deploy: pulled the images of release <SHA>
deploy: wrote /opt/paynudge/.env (mode 0600, owner paynudge)
deploy: stack is up and every container is healthy
deploy: release <SHA> is live: /healthz answers through Caddy
```

If it fails: the last `deploy: ERROR` line names the step. Then, on the server:
`sudo systemctl status paynudge`, `sudo docker compose --project-directory /opt/paynudge ps`,
`sudo docker compose --project-directory /opt/paynudge logs --tail 50 <service>`.

## 6. Staging certificate, then production (P4-AC-02)

**6a. Staging (done on 2026-12-17).** The first deployment used Let's Encrypt **staging**, so the
browser warned about the certificate. The check was:

```bash
echo | openssl s_client -connect "$HOST:443" -servername "$HOST" 2>/dev/null | openssl x509 -noout -issuer
curl -sS --insecure "https://$HOST/healthz"   # {"status":"ok"}
```

The issuer contained `(STAGING)`, and the agent pushed the commit that removes the staging line
from the Caddyfile.

**6b. Production.** On the PR branch:

```bash
git pull
grep -c acme-staging deploy/prod/Caddyfile   # 0: the staging line is gone
make ansible-apply   # copies the Caddyfile; the handler recreates the caddy container
make ansible-apply   # again: changed=0
```

Caddy keeps the old staging certificate in its volume but stores certificates per CA, so it now
requests a production one. That takes a few seconds; then:

```bash
echo | openssl s_client -connect "$HOST:443" -servername "$HOST" 2>/dev/null | openssl x509 -noout -issuer
curl -sS "https://$HOST/healthz"   # no --insecure: the certificate is trusted
```

The issuer is now Let's Encrypt without `(STAGING)`. If the issuer still shows `(STAGING)`
or the TLS handshake fails, read Caddy's log on the server:
`sudo docker compose --project-directory /opt/paynudge logs --tail 50 caddy`, and look for
`certificate obtained successfully` or an ACME error. Do not retry in a loop: production Let's
Encrypt has rate limits on failed validations.

Open the site in a browser and take the padlock screenshot; the address bar shows the IP inside
the hostname, so cover it.

A fresh instance (or a rebuilt one with a new Elastic IP) now gets a production certificate on its
first deployment; the staging step is not repeated.

## 7. Acceptance checks

- **P4-AC-03, a real email through SES.** In the browser: register, add a client whose email is an
  SES-verified address (the account is in the SES sandbox), create an invoice with a past due date
  and send it. The invoice email arrives at once; the scheduler queues the reminder within
  15 minutes. Screenshot the received email with the addresses covered.
- **P4-AC-04, reboot.**

  ```bash
  ssh -i "$KEY" ec2-user@"$IP" "sudo reboot"
  sleep 90
  ssh -i "$KEY" ec2-user@"$IP" "systemctl is-active paynudge; sudo docker ps --format 'table {{.Names}}\t{{.Status}}'"
  curl -sS "https://$HOST/healthz"
  ```

- **P4-AC-05, `.env`.** Mode, owner and the names only, never the values:

  ```bash
  ssh -i "$KEY" ec2-user@"$IP" "sudo stat -c '%a %U:%G %n' /opt/paynudge/.env; sudo cut -d= -f1 /opt/paynudge/.env"
  ```

  Expected `600 paynudge:paynudge`. The secrets come only from SSM; the region and the release SHA
  also appear in Git and are not secret.
- **P4-AC-06, published ports.**

  ```bash
  ssh -i "$KEY" ec2-user@"$IP" "sudo docker ps --format '{{.Names}}  {{.Ports}}'"
  ```

  Only `paynudge-caddy-1` shows `0.0.0.0:80->80/tcp` and `0.0.0.0:443->443/tcp` (plus `[::]`).

## 8. Stop the instance

```bash
aws ec2 stop-instances --region ap-southeast-1 --instance-ids "$INSTANCE_ID" \
  --query 'StoppingInstances[0].CurrentState.Name' --output text
aws ec2 wait instance-stopped --region ap-southeast-1 --instance-ids "$INSTANCE_ID"
```

Stopped, the environment still costs about 6 to 7 USD a month (Elastic IP, disk, ECR; ADR 0019).
At the next start the unit brings the stack back by itself: check with the commands of P4-AC-04.

## Later deployments

`ssh -i "$KEY" ec2-user@"$IP" "sudo /opt/paynudge/deploy.sh <SHA>"` with any SHA whose release run
was green. Run `make ansible-apply` first when `deploy/prod/docker-compose.yml` or the Caddyfile
changed. To go back to the release before, follow [rollback.md](rollback.md). Phase 5 replaces the SSH call with `aws ssm send-command` from the release workflow.

SSH hardening, security updates, the non-root Caddy and the nightly backup (Phase 4 PR 5) are
applied with [server-hardening-backup.md](server-hardening-backup.md); restores follow
[restore.md](restore.md).
