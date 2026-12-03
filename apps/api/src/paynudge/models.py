"""SQLAlchemy models (spec Section 3.5). Tables are added in later Phase 1 pull requests.

Alembic reads ``Base.metadata`` from here, so every model module must be imported below.
"""

from paynudge.db import Base

__all__ = ["Base"]
