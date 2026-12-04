"""Tenant scoping (FR-02).

Every object a user can address by id is loaded through ``get_owned``, which filters by the
authenticated user's id **in the same query**. Another user's object is therefore
indistinguishable from one that does not exist: both return 404, never 403, so ids cannot be
probed to learn what exists.
"""

import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session


def get_owned[M: Any](
    session: Session,
    model: type[M],
    object_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    lock: bool = False,
) -> M:
    """Load ``model`` by id for this user, or raise 404. ``model`` needs ``id`` and ``user_id``.

    ``lock=True`` adds ``FOR UPDATE``: a second request for the same row waits until the first
    one commits, so two state changes (two clicks on Send) cannot interleave.
    """
    query = select(model).where(model.id == object_id, model.user_id == user_id)
    if lock:
        # populate_existing: re-read the row after the lock is granted, never a stale copy.
        query = query.with_for_update().execution_options(populate_existing=True)
    found = session.scalar(query)
    if found is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    return found
