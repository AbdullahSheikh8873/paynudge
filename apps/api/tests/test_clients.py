"""US-02 and FR-02: client management, archiving, and tenant scoping (404, never 403)."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

Headers = dict[str, str]


@pytest.fixture
def alice(auth_headers: Callable[[], Headers]) -> Headers:
    return auth_headers()


@pytest.fixture
def bob(auth_headers: Callable[[], Headers]) -> Headers:
    return auth_headers()


def create(client: TestClient, headers: Headers, **fields: Any) -> dict[str, Any]:
    body = {"name": "Acme Ltd contact", "email": "billing@acme.example", **fields}
    response = client.post("/v1/clients", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


# --- create, read, update ---------------------------------------------------------------------


def test_create_and_get_client(client: TestClient, alice: Headers) -> None:
    created = create(client, alice, name="  Jane Doe ", company="Acme Ltd")
    assert created["name"] == "Jane Doe"
    assert created["company"] == "Acme Ltd"
    assert created["archived_at"] is None
    assert "user_id" not in created

    fetched = client.get(f"/v1/clients/{created['id']}", headers=alice)
    assert fetched.status_code == 200
    assert fetched.json() == created


def test_list_is_sorted_by_name(client: TestClient, alice: Headers) -> None:
    for name in ("Zed", "Amy", "Max"):
        create(client, alice, name=name)
    names = [c["name"] for c in client.get("/v1/clients", headers=alice).json()]
    assert names == ["Amy", "Max", "Zed"]


def test_patch_changes_only_the_fields_sent(client: TestClient, alice: Headers) -> None:
    created = create(client, alice, company="Old Co")
    response = client.patch(
        f"/v1/clients/{created['id']}", json={"name": "New Name"}, headers=alice
    )
    assert response.status_code == 200
    assert response.json()["name"] == "New Name"
    assert response.json()["email"] == created["email"]
    assert response.json()["company"] == "Old Co"


def test_patch_can_clear_company(client: TestClient, alice: Headers) -> None:
    created = create(client, alice, company="Old Co")
    response = client.patch(f"/v1/clients/{created['id']}", json={"company": None}, headers=alice)
    assert response.json()["company"] is None


@pytest.mark.parametrize(
    "payload",
    [
        {"name": None},
        {"email": None},
        {"email": "not-an-email"},
        {"name": ""},
        {"user_id": str(uuid.uuid4())},
    ],
)
def test_invalid_patch_is_422(client: TestClient, alice: Headers, payload: dict[str, Any]) -> None:
    created = create(client, alice)
    response = client.patch(f"/v1/clients/{created['id']}", json=payload, headers=alice)
    assert response.status_code == 422


@pytest.mark.parametrize(
    "payload",
    [
        {"email": "a@example.com"},
        {"name": "No email"},
        {"name": "X", "email": "bad"},
        {"name": "X" * 201, "email": "a@example.com"},
        {"name": "X", "email": "a@example.com", "user_id": str(uuid.uuid4())},
    ],
)
def test_invalid_create_is_422(client: TestClient, alice: Headers, payload: dict[str, Any]) -> None:
    assert client.post("/v1/clients", json=payload, headers=alice).status_code == 422


# --- archive (US-02) ----------------------------------------------------------------------


def test_archive_hides_client_from_default_list(client: TestClient, alice: Headers) -> None:
    kept = create(client, alice, name="Kept")
    archived = create(client, alice, name="Archived")

    response = client.delete(f"/v1/clients/{archived['id']}", headers=alice)
    assert response.status_code == 204

    default_list = client.get("/v1/clients", headers=alice).json()
    assert [c["id"] for c in default_list] == [kept["id"]]

    full_list = client.get("/v1/clients", params={"include_archived": True}, headers=alice).json()
    assert {c["id"] for c in full_list} == {kept["id"], archived["id"]}


def test_archived_client_is_still_readable_by_id(client: TestClient, alice: Headers) -> None:
    created = create(client, alice)
    client.delete(f"/v1/clients/{created['id']}", headers=alice)
    response = client.get(f"/v1/clients/{created['id']}", headers=alice)
    assert response.status_code == 200
    assert response.json()["archived_at"] is not None


def test_archiving_twice_keeps_the_first_timestamp(client: TestClient, alice: Headers) -> None:
    created = create(client, alice)
    client.delete(f"/v1/clients/{created['id']}", headers=alice)
    first = client.get(f"/v1/clients/{created['id']}", headers=alice).json()["archived_at"]
    assert client.delete(f"/v1/clients/{created['id']}", headers=alice).status_code == 204
    second = client.get(f"/v1/clients/{created['id']}", headers=alice).json()["archived_at"]
    assert first == second


# --- tenant scoping (FR-02): another user's client is 404, never 403 --------------------------


def test_list_shows_only_own_clients(client: TestClient, alice: Headers, bob: Headers) -> None:
    create(client, alice, name="Alice's client")
    create(client, bob, name="Bob's client")
    assert [c["name"] for c in client.get("/v1/clients", headers=alice).json()] == [
        "Alice's client"
    ]
    assert [c["name"] for c in client.get("/v1/clients", headers=bob).json()] == ["Bob's client"]


@pytest.mark.parametrize(
    ("method", "body"),
    [("GET", None), ("PATCH", {"name": "Hijacked"}), ("DELETE", None)],
)
def test_other_users_client_is_404(
    client: TestClient, alice: Headers, bob: Headers, method: str, body: dict[str, str] | None
) -> None:
    bobs = create(client, bob, name="Bob's client")
    response = client.request(method, f"/v1/clients/{bobs['id']}", json=body, headers=alice)
    assert response.status_code == 404
    assert response.json() == {"detail": "Not found"}

    # Bob's client is unchanged and not archived.
    after = client.get(f"/v1/clients/{bobs['id']}", headers=bob).json()
    assert after["name"] == "Bob's client"
    assert after["archived_at"] is None


def test_unknown_id_gives_the_same_404_as_another_users_id(
    client: TestClient, alice: Headers, bob: Headers
) -> None:
    bobs = create(client, bob)
    other_users = client.get(f"/v1/clients/{bobs['id']}", headers=alice)
    missing = client.get(f"/v1/clients/{uuid.uuid4()}", headers=alice)
    assert other_users.status_code == missing.status_code == 404
    assert other_users.json() == missing.json()


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/v1/clients"),
        ("POST", "/v1/clients"),
        ("GET", f"/v1/clients/{uuid.uuid4()}"),
        ("PATCH", f"/v1/clients/{uuid.uuid4()}"),
        ("DELETE", f"/v1/clients/{uuid.uuid4()}"),
    ],
)
def test_every_clients_endpoint_requires_login(client: TestClient, method: str, path: str) -> None:
    assert client.request(method, path).status_code == 401
