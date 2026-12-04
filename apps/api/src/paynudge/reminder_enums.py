"""Reminder kinds and statuses (spec Section 3.5). PostgreSQL enums use the string values."""

from enum import StrEnum


class ReminderKind(StrEnum):
    BEFORE_3D = "before_3d"
    DUE = "due"
    AFTER_3D = "after_3d"
    AFTER_7D = "after_7d"


class ReminderStatus(StrEnum):
    PENDING = "pending"  # waiting for its time; the scheduler (PR 6) queues it when due
    QUEUED = "queued"  # pushed to Redis; only a queued reminder is ever sent by the worker
    SENT = "sent"
    CANCELLED = "cancelled"  # invoice paid or paused (FR-10)
    FAILED = "failed"  # gave up after 5 attempts (FR-11)
