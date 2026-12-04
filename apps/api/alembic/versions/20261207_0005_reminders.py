"""reminders (US-06, FR-07, FR-09, FR-10).

UNIQUE (invoice_id, kind) is what makes creating reminders idempotent: the database itself
refuses a second reminder of the same kind for the same invoice.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

reminder_kind = sa.Enum("before_3d", "due", "after_3d", "after_7d", name="reminder_kind")
reminder_status = sa.Enum(
    "pending", "queued", "sent", "cancelled", "failed", name="reminder_status"
)


def upgrade() -> None:
    op.create_table(
        "reminders",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column("kind", reminder_kind, nullable=False),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", reminder_status, server_default="pending", nullable=False),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.CheckConstraint("attempts >= 0", name=op.f("ck_reminders_attempts_non_negative")),
        sa.ForeignKeyConstraint(
            ["invoice_id"],
            ["invoices.id"],
            name=op.f("fk_reminders_invoice_id_invoices"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reminders")),
        sa.UniqueConstraint("invoice_id", "kind", name=op.f("uq_reminders_invoice_id_kind")),
    )
    op.create_index("ix_reminders_status_scheduled_for", "reminders", ["status", "scheduled_for"])


def downgrade() -> None:
    op.drop_index("ix_reminders_status_scheduled_for", table_name="reminders")
    op.drop_table("reminders")
    reminder_status.drop(op.get_bind(), checkfirst=True)
    reminder_kind.drop(op.get_bind(), checkfirst=True)
