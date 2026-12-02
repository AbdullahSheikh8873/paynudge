# Runbook: Phase 0 account and tooling setup (manual, owner only)

These steps change AWS or GitHub state or need `sudo`, so the owner performs them by hand.
Save each screenshot into `docs/evidence/p0/` with the file name shown.
Never paste an account ID, access key or password into this repository.

## 1. Local tooling (WSL)

The Docker Compose v2 plugin is missing (`docker: unknown command: docker compose`).

```bash
sudo apt-get update
sudo apt-get install -y docker-compose-v2
docker compose version          # record the version in docs/versions.md
```

## 2. AWS root user — P0-AC-03 (SEC-07)

1. Sign in as root → **IAM → Security credentials**.
2. **Multi-factor authentication**: assign an MFA device (authenticator app or security key).
3. **Access keys**: there must be none. If any exist, deactivate and delete them.
4. Screenshot the page showing MFA assigned and no access keys → `docs/evidence/p0/root-mfa-no-keys.png`.
   Crop or blur the account ID.

## 3. Daily administrator identity

Preferred: **IAM Identity Center** in `ap-southeast-1` → create a user, a permission set
`AdministratorAccess`, assign it to the account, then configure the CLI:

```bash
aws configure sso                 # SSO region: ap-southeast-1, default region: ap-southeast-1
aws sso login --profile CHANGE_ME
```

From here on use only this identity; root is for billing only.

## 4. Region

Use `ap-southeast-1` everywhere (recorded in `docs/versions.md`). Set it as the console default.

## 5. S3 Block Public Access (account level)

Console: **S3 → Block Public Access settings for this account → Edit → tick all four → Save**.

## 6. Cost guardrails — P0-AC-04 (before creating any resource)

**AWS Budgets** (Billing and Cost Management → Budgets → Create budget → Cost budget):

| Field | Value |
|---|---|
| Name | `paynudge-monthly` |
| Period | Monthly, recurring |
| Amount | 20 USD |
| Alerts | 50% actual, 80% actual, 100% actual, 100% forecasted |
| Recipient | your own email address |

Screenshot the budget with its four alerts → `docs/evidence/p0/budget-20usd.png`.

**Cost Anomaly Detection** (Billing and Cost Management → Cost Anomaly Detection):
create an **AWS services** monitor and an alert subscription that emails you (individual alerts,
threshold e.g. 5 USD). Screenshot → `docs/evidence/p0/cost-anomaly.png`.

## 7. Verification (read-only commands, safe to run)

```bash
aws iam get-account-summary --query 'SummaryMap.{RootMFA:AccountMFAEnabled,RootKeys:AccountAccessKeysPresent}'
# expected: RootMFA = 1, RootKeys = 0
aws budgets describe-budgets --account-id "$(aws sts get-caller-identity --query Account --output text)" \
  --query 'Budgets[].{Name:BudgetName,Limit:BudgetLimit.Amount}'
aws s3control get-public-access-block --account-id "$(aws sts get-caller-identity --query Account --output text)"
```

Do not save the output of the last two commands to evidence without removing the account ID.

## 8. GitHub `main` protection — P0-AC-02

Already enabled by the owner. Confirm under **Settings → Branches / Rulesets** for `main`:
pull request required, force pushes blocked, linear history. The required status checks are added in
Phase 2, once the workflows exist. Screenshot → `docs/evidence/p0/branch-protection.png`.
