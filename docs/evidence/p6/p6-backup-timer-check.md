# Backup timer: fires by itself (Phase 6 task 1)

Checked by the owner on the server on 2026-12-23 with step 8 of
[`server-hardening-backup.md`](../../runbooks/server-hardening-backup.md). This note records the owner's result;
the raw output stays outside the repository, because the repository is public.

- `paynudge-backup.timer` started the backup by itself on **two nights**, at about 19:00 UTC.
- The last run ended with `Result=success`.
- **No restart in between:** the server had been up since 22 December, 11:26 UTC, so these were scheduled runs and not
  the catch-up run that `Persistent=true` starts after a boot.

The backup taken by hand before INC-002 on 24 December is a separate one
([INC-002](../../incidents/INC-002-failed-release-rollback.md)).
