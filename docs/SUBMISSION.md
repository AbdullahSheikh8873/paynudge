# PayNudge: submission

A small invoicing application with a complete DevOps platform around it: containers, a pipeline with security gates,
AWS infrastructure as code, automatic deployment, rollback, backups and two incident drills.

| | |
|---|---|
| **Video** | https://lnkd.in/p/dcq3KeP2 |
| **Live site** | `LIVE_SITE_LINK_IN_THE_SUBMISSION_FORM` (not written here, because the name contains the server's IP address) |
| **Repository** | <https://github.com/AbdullahSheikh8873/paynudge> |
| **Author** | Abdullah Sheikh, December 2026 |

## What to look at first (3 minutes)

| Time | Open | What it shows |
|---|---|---|
| 0:00 | [README: architecture and measured results](../README.md#architecture) | The whole system in one picture, and what it achieves |
| 0:45 | [A real release run](https://github.com/AbdullahSheikh8873/paynudge/actions/runs/51568451741) | Scan, push and deploy after one merge, 4 min 26 s, no SSH and no stored AWS key |
| 1:15 | [INC-002](incidents/INC-002-failed-release-rollback.md) | A release that passed every check and still broke the site: why, and the 29-second rollback |
| 2:15 | [Phase 5 acceptance table](evidence/p5/phase5-acceptance.md) | How each requirement is proven, and the known gaps |

**With more time:** [INC-001](incidents/INC-001-vulnerable-base-image.md) (the pipeline blocks a vulnerable image), the
[deploy role decision](adr/0026-deploy-role-and-ssm-document.md) (least privilege), and
[how AI was used](AI-USAGE.md).

## Course requirements

| Requirement | Where |
|---|---|
| Working CI/CD pipeline with DevSecOps checks | [`.github/workflows`](../.github/workflows), [Phase 2](evidence/p2/phase2-acceptance.md), [Phase 5](evidence/p5/phase5-acceptance.md) |
| Live deployment on the cloud | AWS EC2 with HTTPS: [Phase 3](evidence/p3/phase3-acceptance.md), [Phase 4](evidence/p4/phase4-acceptance.md) |
| README with an architecture diagram | [README](../README.md) |
| Demo video, 3 to 5 minutes | Link above |
| Incident handling and root cause analysis | [INC-001](incidents/INC-001-vulnerable-base-image.md), [INC-002](incidents/INC-002-failed-release-rollback.md) |
| Documented use of AI tools | [AI-USAGE.md](AI-USAGE.md) |
| Resume and LinkedIn | Sent with the submission |

## Good to know

- **Trying the live site:** you can register with any email address. Invoices sent from there only reach addresses verified
  in Amazon SES, because the account is in the SES sandbox. The local version shows every email (`make up`).
- **The site stays up until the project has been graded.** After that the server is stopped to save cost.
- **Not finished:** two of seven Phase 3 criteria, and the rest of Phase 6 (security review of the running images,
  monitoring). The [README](../README.md#limitations) lists the limitations.
