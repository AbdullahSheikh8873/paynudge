"""Client management (US-02, FR-02). Clients are archived, never deleted."""

import logging
import uuid
from datetime import UTC, datetime
from typing import Annotated, Self

from fastapi import APIRouter, Response, status
from pydantic import BaseModel, ConfigDict, EmailStr, StringConstraints, model_validator
from sqlalchemy import select

from paynudge.api.deps import CurrentUser, DbSession
from paynudge.api.scoping import get_owned
from paynudge.models import Client

log = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/clients", tags=["clients"])

Text200 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class ClientCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Text200
    email: EmailStr
    company: Text200 | None = None


class ClientUpdate(BaseModel):
    """PATCH: only the fields sent are changed. ``company`` may be set to null to clear it."""

    model_config = ConfigDict(extra="forbid")

    name: Text200 | None = None
    email: EmailStr | None = None
    company: Text200 | None = None

    @model_validator(mode="after")
    def required_fields_not_null(self) -> Self:
        for field in ("name", "email"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class ClientResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    email: str
    company: str | None
    archived_at: datetime | None
    created_at: datetime


@router.get("", response_model=list[ClientResponse])
def list_clients(
    user: CurrentUser, session: DbSession, include_archived: bool = False
) -> list[Client]:
    query = select(Client).where(Client.user_id == user.id)
    if not include_archived:
        query = query.where(Client.archived_at.is_(None))
    return list(session.scalars(query.order_by(Client.name, Client.id)))


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ClientResponse)
def create_client(body: ClientCreate, user: CurrentUser, session: DbSession) -> Client:
    client = Client(user_id=user.id, **body.model_dump())
    session.add(client)
    session.commit()
    log.info("client created", extra={"user_id": str(user.id), "client_id": str(client.id)})
    return client


@router.get("/{client_id}", response_model=ClientResponse)
def get_client(client_id: uuid.UUID, user: CurrentUser, session: DbSession) -> Client:
    return get_owned(session, Client, client_id, user.id)


@router.patch("/{client_id}", response_model=ClientResponse)
def update_client(
    client_id: uuid.UUID, body: ClientUpdate, user: CurrentUser, session: DbSession
) -> Client:
    client = get_owned(session, Client, client_id, user.id)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(client, field, value)
    session.commit()
    return client


@router.delete("/{client_id}", status_code=status.HTTP_204_NO_CONTENT)
def archive_client(client_id: uuid.UUID, user: CurrentUser, session: DbSession) -> Response:
    """Archive the client (US-02). Repeating the call is harmless."""
    client = get_owned(session, Client, client_id, user.id)
    if client.archived_at is None:
        client.archived_at = datetime.now(UTC)
        session.commit()
        log.info("client archived", extra={"user_id": str(user.id), "client_id": str(client.id)})
    return Response(status_code=status.HTTP_204_NO_CONTENT)
