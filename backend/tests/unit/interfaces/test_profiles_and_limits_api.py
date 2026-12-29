"""Contrat HTTP des profils de nettoyage (historique des règles) et des limites publiées."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from csvclinic.bootstrap import Adapters
from csvclinic.infrastructure.settings import Settings
from csvclinic.interfaces.http.app import API_PREFIX, create_app
from tests.fakes import (
    FakeClock,
    FakeHasher,
    MemoryDatabase,
    MemorySeenRowsStore,
    MemoryStorage,
    MemoryUnitOfWork,
    SequentialIds,
)

PASSWORD = "mot-de-passe-long-1"
RULES = {
    "trimValues": True,
    "normalizeEmptyValues": True,
    "removeExactDuplicates": True,
    "hasHeader": None,
}


@dataclass
class World:
    app: FastAPI

    def client(self) -> TestClient:
        return TestClient(self.app)


@pytest.fixture
def world() -> Iterator[World]:
    db = MemoryDatabase()
    adapters = Adapters(
        clock=FakeClock(),
        ids=SequentialIds(),
        storage=MemoryStorage(),
        hasher=FakeHasher(),
        seen_rows=MemorySeenRowsStore(),
        uow_factory=lambda: MemoryUnitOfWork(db),
    )
    settings = Settings(_env_file=None, session_secret="secret-de-test-123456")
    return World(create_app(settings, adapters))


def url(path: str) -> str:
    return f"{API_PREFIX}{path}"


def register(client: TestClient, email: str = "alice@example.com") -> dict[str, Any]:
    response = client.post(url("/auth/register"), json={"email": email, "password": PASSWORD})
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def csrf(session: dict[str, Any]) -> dict[str, str]:
    return {"X-CSRF-Token": session["csrfToken"]}


def rules(**overrides: Any) -> dict[str, Any]:
    return {**RULES, **overrides}


def test_limits_are_published_for_the_interface(world: World) -> None:
    response = world.client().get(url("/limits"))

    assert response.status_code == 200
    assert response.json() == {"maxUploadBytes": 10 * 1024 * 1024, "maxDataRows": 100_000}


def test_a_profile_is_created_listed_and_read(world: World) -> None:
    client = world.client()
    session = register(client)

    created = client.post(
        url("/cleaning-profiles"),
        json={"name": "Import CRM", "options": rules(trimValues=False)},
        headers=csrf(session),
    )

    assert created.status_code == 201
    body = created.json()
    assert body["name"] == "Import CRM"
    assert body["version"] == 1
    assert body["options"]["trimValues"] is False
    listing = client.get(url("/cleaning-profiles"), params={"page": 1, "pageSize": 20}).json()
    assert set(listing) == {"items", "page", "pageSize", "total"}
    assert listing["total"] == 1
    assert client.get(url(f"/cleaning-profiles/{body['id']}")).json()["name"] == "Import CRM"


def test_changing_rules_publishes_a_new_version_with_its_author(world: World) -> None:
    client = world.client()
    session = register(client)
    profile_id = client.post(
        url("/cleaning-profiles"),
        json={"name": "CRM", "options": rules()},
        headers=csrf(session),
    ).json()["id"]

    revised = client.patch(
        url(f"/cleaning-profiles/{profile_id}"),
        json={"name": "CRM", "options": rules(removeExactDuplicates=False)},
        headers=csrf(session),
    )

    assert revised.status_code == 200
    assert revised.json()["version"] == 2
    history = client.get(url(f"/cleaning-profiles/{profile_id}/versions")).json()
    assert [item["version"] for item in history["items"]] == [2, 1]
    assert history["items"][0]["changedByEmail"] == "alice@example.com"
    assert history["items"][0]["options"]["removeExactDuplicates"] is False


def test_a_duplicate_profile_name_is_a_field_error(world: World) -> None:
    client = world.client()
    session = register(client)
    client.post(url("/cleaning-profiles"), json={"name": "CRM"}, headers=csrf(session))

    response = client.post(url("/cleaning-profiles"), json={"name": "CRM"}, headers=csrf(session))

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "PROFILE_NAME_TAKEN"
    assert error["fields"][0]["field"] == "name"


def test_profile_writes_require_the_csrf_token(world: World) -> None:
    client = world.client()
    register(client)

    response = client.post(url("/cleaning-profiles"), json={"name": "CRM"})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_INVALID"


def test_a_profile_can_be_deleted(world: World) -> None:
    client = world.client()
    session = register(client)
    profile_id = client.post(
        url("/cleaning-profiles"), json={"name": "CRM"}, headers=csrf(session)
    ).json()["id"]

    assert (
        client.delete(url(f"/cleaning-profiles/{profile_id}"), headers=csrf(session)).status_code
        == 204
    )
    assert client.get(url(f"/cleaning-profiles/{profile_id}")).status_code == 404


def test_a_run_records_the_profile_version_it_applied(world: World, load_fixture: Any) -> None:
    client = world.client()
    session = register(client)
    profile_id = client.post(
        url("/cleaning-profiles"), json={"name": "CRM"}, headers=csrf(session)
    ).json()["id"]
    job_id = client.post(
        url("/csv/jobs"),
        files={"file": ("clients.csv", b"nom\nAlice\n", "text/csv")},
        headers=csrf(session),
    ).json()["id"]

    run = client.post(
        url(f"/csv/jobs/{job_id}/run"),
        json={**RULES_BODY, "profileId": profile_id, "profileVersion": 1},
        headers=csrf(session),
    )

    assert run.status_code == 202
    assert run.json()["rulesSource"] == {
        "profileId": profile_id,
        "profileName": "CRM",
        "profileVersion": 1,
    }


def test_a_run_whose_rules_differ_from_the_profile_is_refused(world: World) -> None:
    client = world.client()
    session = register(client)
    profile_id = client.post(
        url("/cleaning-profiles"), json={"name": "CRM"}, headers=csrf(session)
    ).json()["id"]
    job_id = client.post(
        url("/csv/jobs"),
        files={"file": ("clients.csv", b"nom\nAlice\n", "text/csv")},
        headers=csrf(session),
    ).json()["id"]

    run = client.post(
        url(f"/csv/jobs/{job_id}/run"),
        json={**RULES_BODY, "trimValues": False, "profileId": profile_id},
        headers=csrf(session),
    )

    assert run.status_code == 400
    assert run.json()["error"]["code"] == "RULES_MISMATCH"


RULES_BODY: dict[str, Any] = {
    "trimValues": True,
    "normalizeEmptyValues": True,
    "removeExactDuplicates": True,
    "hasHeader": None,
}
