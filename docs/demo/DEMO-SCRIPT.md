# Demo video script (6 minutes)

**The course asks for 3 to 5 minutes.** This script runs 6:00. Leave out the parts marked **[CUT]** and it runs 4:55:

| Cut | Saves |
|---|---|
| Scene 2: the public invoice page | 20 s |
| Scene 7: backup and hardening, the whole scene | 30 s |
| Scene 8: the cost sentences | 15 s |

The "Say" texts are a starting point. Say them in your own words, slowly.

## Before you record

**Hide**

- [ ] **Host name.** It contains the server's IP. It shows in the address bar, the tab, the link preview at the bottom
      left when you point at a link, browser error pages and the invoice email. Record the live site in full screen
      (`F11`) and keep the mouse away from the top edge and from links you do not click.
- [ ] **Other tabs and windows.** Use a new browser window with a clean profile: no bookmarks bar, no other tabs, no
      saved-password pop-ups.
- [ ] **Confirmation boxes on the live site.** **Send invoice**, **Mark paid** and similar buttons open a browser box titled
      with the host name, even in full screen. Never press them on the live site while recording. Scene 2 does this on the
      local copy, where the box only says `localhost`.
- [ ] **Notifications, taskbar, desktop.** Turn on Do Not Disturb. Record the browser window, not the whole desktop.
- [ ] **Account IDs, bucket names, ARNs.** Do not open the AWS console or a terminal at all. Everything needed is on GitHub.
- [ ] **E-mail addresses.** On the live site, do not open the **Clients** page. Never show your inbox.
- [ ] **GitHub.** Do not open Settings. Close the profile menu.

**Prepare**

- [ ] Window A: log in to the **live** site and stay on the dashboard. It should show at least 1 overdue invoice and 1 reminder
      sent, as after the drill.
- [ ] Window C: the **local** copy. In WSL run `make up`, then `make seed`. Log in at <http://localhost:3000> as
      `demo@example.com` (password: `DEMO_PASSWORD` in `deploy/local/.env`; do not show that file). Open the draft invoice
      "Website redesign". In a second tab open Mailpit, <http://localhost:8025>, and delete old messages there if you want an
      empty list.
- [ ] Open these in window B, in this order, zoom 125%:
  1. [README](../../README.md)
  2. [Pull request 16](https://github.com/AbdullahSheikh8873/paynudge/pull/16), scrolled to the checks
  3. [INC-001](../incidents/INC-001-vulnerable-base-image.md)
  4. [Release run of #39](https://github.com/AbdullahSheikh8873/paynudge/actions/runs/51568451741)
  5. [Deployments, prod](https://github.com/AbdullahSheikh8873/paynudge/deployments/prod)
  6. [INC-002 red run](https://github.com/AbdullahSheikh8873/paynudge/actions/runs/51562221258)
  7. [Outage screenshot](../evidence/p5/p5-inc002-outage.png)
  8. [INC-002 rollback run](https://github.com/AbdullahSheikh8873/paynudge/actions/runs/51563177200)
  9. [INC-002 report](../incidents/INC-002-failed-release-rollback.md)
  10. [Restore drill](../evidence/p6/p6-restore-drill-redacted.txt)
- [ ] Do not merge or roll back anything live while recording. The finished runs show the same thing without the risk.
- [ ] Record 10 seconds as a test and check the sound and what is visible.

## The script

### Scene 1 — What it is (0:00 to 0:25)
**Screen:** README, top.

> This is PayNudge. Freelancers often get paid late, and chasing clients is awkward. PayNudge sends the reminders for
> them, until the invoice is paid. The application is small on purpose. The project is the platform around it: how a change
> gets tested, scanned, deployed and, if needed, rolled back.

### Scene 2 — The product, live (0:25 to 1:25)
**Screen:** window A (live, full screen with `F11`), then window C (local).

| Time | Do | Say |
|---|---|---|
| 0:25 | Window A: the dashboard. Do not click | "This is the live site on AWS. One invoice is overdue, and its reminder was sent automatically. I did nothing for that." |
| 0:40 | Window C: the draft invoice. Press **Send invoice** and confirm | "To show the sending I use my local copy, the same application in the same containers. Sending plans four reminders: before, on and after the due date." |
| 0:55 | Window C: Mailpit, open the new email | "The client gets this email. A database rule and a lock make sure the same reminder is never sent twice." |
| 1:05 | **[CUT]** Click the link in the email | "The client sees the invoice without an account. The link contains a long random code, so nobody can guess it. When I mark the invoice as paid, the remaining reminders are cancelled." |

### Scene 3 — Architecture (1:25 to 2:10)
**Screen:** window B, tab 1, README diagram.

> Everything runs on one server on AWS, in containers. Caddy is the only one open to the internet and handles HTTPS.
> Behind it are the web app, the API, and a scheduler and worker that send the reminders.
> Terraform creates the AWS resources and Ansible configures the server. I chose one server with Docker Compose instead of
> Kubernetes: for a three-week project with this traffic, Kubernetes would add cost and complexity without a benefit.

### Scene 4 — Security checks on a pull request (2:10 to 3:00)
**Screen:** tab 2 (red `secrets` check), then tab 3 (INC-001, summary and findings table).

> Every pull request must pass seven checks before it can be merged. Here I committed a fake AWS key on purpose, and
> Gitleaks blocked it.
> In my first incident drill I used an old base image. Trivy found six critical vulnerabilities, the check turned red and
> the merge was blocked. I fixed the image and the same check passed. The rule is: a critical problem that has a fix
> stops the release. High ones are reported.

**Hide:** on pull request 16, stay on the checks. Do not open "Files changed".

### Scene 5 — From merge to live (3:00 to 3:50)
**Screen:** tab 4 (the release run), then tab 5 (deployment history).

> After a merge, no manual step is left. The pipeline builds three images, scans them, lists what is inside them, and
> pushes exactly the images it scanned. Then it deploys them and tests the live site from outside.
> This run took four minutes and twenty-six seconds. There is no SSH, and no AWS key is stored in GitHub. GitHub gets a
> short-lived token, and its role can run only one command on one server. Every deployment is recorded here.

### Scene 6 — When it goes wrong: INC-002 (3:50 to 4:50)
**Screen:** tab 6 (red run), tab 7 (outage), tab 8 (rollback run), tab 9 (report, "Root cause").

> Green checks do not mean that production works. For the second drill I released a version that needed a new setting, and
> the setting was missing in production. All checks were green, and the site went down.
> The pipeline noticed after eight seconds. I started the rollback with one command and the site was back twenty-nine
> seconds later. The whole outage was 143 seconds, and most of that was waiting for me.
> The cause: the pipeline never starts the production configuration before a release. That is the first thing I would add.

### Scene 7 — Backup and hardening (4:50 to 5:20) **[CUT]**
**Screen:** tab 10 (restore drill).

> A backup only counts if you can restore it. The database is saved to S3 every night. I restored one into an empty
> database, compared the row counts, and it took 346 seconds. The server may upload backups but cannot read or delete
> them. The application containers do not run as root.

### Scene 8 — Cost, limits and AI (5:20 to 6:00)
**Screen:** tab 1, README, "Limitations", then "Credits".

> **[CUT]** The estimated cost is about 26 dollars a month, or 6 to 7 when the server is stopped. There is no NAT gateway
> and no load balancer.
>
> The honest limits: it is one server, without its own domain, and there is no monitoring between deployments yet. I used
> AI to write much of the code, and I made the decisions, ran every command that changed AWS and checked the results. The log is in
> the repository. Thank you for watching.

## After recording

- [ ] Watch the whole video once at normal speed, only looking for the host name, an IP address, an e-mail address or
      another tab. Cut or blur what you find.
- [ ] Check the length: at most 5:00 for the submission.
- [ ] Upload it as **unlisted**, open the link in a private window, and check the title and thumbnail too.
- [ ] Put the link in [SUBMISSION.md](../SUBMISSION.md) in place of `VIDEO_LINK_HERE`.
