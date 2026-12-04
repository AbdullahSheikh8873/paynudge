"""reminders.queued_at and reminders.next_attempt_at (FR-08, FR-11; ADR 0010).

queued_at: when the scheduler last pushed the reminder id to Redis, so a message lost from the
queue can be pushed again. next_attempt_at: after a failed send, the reminder is not queued
again before this time, so a mail outage cannot use up all 5 attempts within seconds.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("reminders", sa.Column("queued_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "reminders", sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("reminders", "next_attempt_at")
    op.drop_column("reminders", "queued_at")
