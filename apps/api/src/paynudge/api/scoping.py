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
    session: Session, model: type[M], object_id: uuid.UUID, user_id: uuid.UUID
) -> M:
    """Load ``model`` by id for this user, or raise 404. ``model`` needs ``id`` and ``user_id``."""
    query = select(model).where(model.id == object_id, model.user_id == user_id)
    found = session.scalar(query)
    if found is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    return found
