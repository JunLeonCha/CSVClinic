"""Contrat HTTP : statuts, enveloppe d'erreur, CSRF, origine, taille (CA-02) et parcours complet."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response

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
MB = 1024 * 1024


@dataclass
class World:
    app: FastAPI
    db: MemoryDatabase
    storage: MemoryStorage
    clock: FakeClock

    def client(self) -> TestClient:
        return TestClient(self.app)


@pytest.fixture
def world() -> World:
    db = MemoryDatabase()
    storage = MemoryStorage()
    clock = FakeClock()
    adapters = Adapters(
        clock=clock,
        ids=SequentialIds(),
        storage=storage,
        hasher=FakeHasher(),
        seen_rows=MemorySeenRowsStore(),
        uow_factory=lambda: MemoryUnitOfWork(db),
    )
    settings = Settings(_env_file=None, session_secret="secret-de-test-123456")
    return World(create_app(settings, adapters), db, storage, clock)


def url(path: str) -> str:
    return f"{API_PREFIX}{path}"


def register(client: TestClient, email: str = "alice@example.com") -> dict[str, Any]:
    response = client.post(url("/auth/register"), json={"email": email, "password": PASSWORD})
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def csrf(session: dict[str, Any]) -> dict[str, str]:
    return {"X-CSRF-Token": session["csrfToken"]}


def upload(
    client: TestClient, session: dict[str, Any], data: bytes, name: str = "clients.csv"
) -> Response:
    return client.post(
        url("/csv/jobs"),
        files={"file": (name, data, "text/csv")},
        headers=csrf(session),
    )


def test_health_probes_are_public(world: World) -> None:
    client = world.client()

    assert client.get(url("/health/live")).json() == {"status": "ok"}
    ready = client.get(url("/health/ready"))
    assert ready.status_code == 200
    assert ready.json()["checks"] == {"database": "ok"}


def test_readiness_reports_503_when_the_database_is_down() -> None:
    adapters = Adapters(
        readiness_check=lambda: False,
        uow_factory=lambda: MemoryUnitOfWork(MemoryDatabase()),
    )
    app = create_app(Settings(_env_file=None, session_secret="secret-de-test-123456"), adapters)

    response = TestClient(app).get(url("/health/ready"))

    assert response.status_code == 503
    assert response.headers["Retry-After"] == "5"


def test_register_sets_an_http_only_session_cookie_and_returns_the_workspace(
    world: World,
) -> None:
    client = world.client()

    response = client.post(
        url("/auth/register"), json={"email": "alice@example.com", "password": PASSWORD}
    )

    assert response.status_code == 201
    cookie = response.headers["set-cookie"].lower()
    assert "csvclinic_session=" in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    body = response.json()
    assert body["role"] == "ADMIN"
    assert body["workspace"]["retentionHours"] == 24
    assert body["user"]["email"] == "alice@example.com"


def test_duplicate_registration_uses_the_stable_error_envelope(world: World) -> None:
    client = world.client()
    register(client)

    response = client.post(
        url("/auth/register"), json={"email": "alice@example.com", "password": PASSWORD}
    )

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "EMAIL_ALREADY_REGISTERED"
    assert error["requestId"]
    assert error["fields"] == [{"field": "email", "message": error["message"]}]


def test_validation_errors_name_the_field_in_french(world: World) -> None:
    response = world.client().post(url("/auth/register"), json={"email": "alice@example.com"})

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert {"field": "password", "message": "Champ obligatoire."} in error["fields"]


def test_login_errors_are_generic(world: World) -> None:
    client = world.client()
    register(client)

    response = client.post(
        url("/auth/login"), json={"email": "alice@example.com", "password": "faux"}
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert response.json()["error"]["message"] == "E-mail ou mot de passe incorrect."


def test_the_session_endpoint_requires_a_cookie(world: World) -> None:
    response = world.client().get(url("/auth/me"))

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "SESSION_REQUIRED"


def test_logout_ends_the_session(world: World) -> None:
    client = world.client()
    session = register(client)

    assert client.post(url("/auth/logout"), headers=csrf(session)).status_code == 204
    assert client.get(url("/auth/me")).status_code == 401


def test_unsafe_requests_without_the_csrf_token_are_refused(world: World) -> None:
    client = world.client()
    register(client)

    response = client.post(
        url("/csv/jobs"), files={"file": ("clients.csv", b"nom\nAlice\n", "text/csv")}
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_INVALID"


def test_requests_from_a_foreign_origin_are_refused(world: World) -> None:
    response = world.client().post(
        url("/auth/login"),
        json={"email": "alice@example.com", "password": PASSWORD},
        headers={"Origin": "https://evil.example"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ORIGIN_NOT_ALLOWED"


def test_responses_carry_security_headers_and_a_request_id(world: World) -> None:
    response = world.client().get(url("/health/live"), headers={"X-Request-ID": "req-abcdef123"})

    assert response.headers["X-Request-ID"] == "req-abcdef123"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Cache-Control"] == "no-store"


def test_unknown_routes_use_the_error_envelope(world: World) -> None:
    response = world.client().get(url("/inexistant"))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_a_file_above_the_limit_is_refused_before_it_is_processed(world: World) -> None:  # CA-02
    client = world.client()
    session = register(client)
    oversized = b"nom\n" + b"x" * (10 * MB + 2 * MB)

    response = upload(client, session, oversized)

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "FILE_TOO_LARGE"
    assert world.db.jobs == {}
    assert world.storage.files == {}


def test_a_file_just_above_the_limit_is_refused_by_the_use_case(world: World) -> None:
    client = world.client()
    session = register(client)
    just_over = b"nom\n" + b"x" * (10 * MB)

    response = upload(client, session, just_over)

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "FILE_TOO_LARGE"
    assert world.db.jobs == {}


def test_only_csv_files_are_accepted(world: World) -> None:
    client = world.client()
    session = register(client)

    response = upload(client, session, b"nom\nAlice\n", name="clients.xlsx")

    assert response.status_code == 400
    assert response.json()["error"]["fields"][0]["field"] == "file"


def test_a_job_goes_from_upload_to_download_through_the_api(
    world: World, load_fixture: Callable[[str], bytes]
) -> None:
    client = world.client()
    session = register(client)

    created = upload(client, session, load_fixture("bom_utf8.csv"))
    assert created.status_code == 201
    job = created.json()
    job_url = url(f"/csv/jobs/{job['id']}")
    assert job["status"] == "UPLOADED"
    assert job["downloadable"] is False

    preview = client.get(f"{job_url}/preview").json()
    assert preview["columns"] == ["nom", "ville", "montant", "statut"]
    assert preview["previewLimit"] == 20
    assert preview["rows"][0][0] == "  Alice "

    queued = client.post(f"{job_url}/run", json={}, headers=csrf(session))
    assert queued.status_code == 202
    assert queued.json()["status"] == "QUEUED"
    assert queued.json()["options"] == {
        "trimValues": True,
        "normalizeEmptyValues": True,
        "removeExactDuplicates": True,
        "hasHeader": None,
    }
    again = client.post(f"{job_url}/run", json={}, headers=csrf(session))
    assert again.status_code == 409
    assert client.get(f"{job_url}/download").json()["error"]["code"] == "JOB_NOT_READY"

    world_container = world.app.state.container
    assert world_container.process_next_job.execute() is True

    finished = client.get(job_url).json()
    assert finished["status"] == "COMPLETED"
    assert finished["downloadable"] is True
    assert finished["report"]["rowsIn"] == 4
    assert finished["report"]["rowsOut"] == 3
    assert finished["report"]["duplicatesRemoved"] == 1

    download = client.get(f"{job_url}/download")
    assert download.status_code == 200
    assert download.headers["content-type"].startswith("text/csv")
    assert download.headers["Content-Disposition"] == 'attachment; filename="clients-clean.csv"'
    assert download.content.startswith(b"\xef\xbb\xbfnom,ville,montant,statut\n")

    assert client.delete(job_url, headers=csrf(session)).status_code == 204
    assert client.get(job_url).status_code == 404


def test_a_malformed_file_ends_as_a_visible_failure(  # CA-03
    world: World, load_fixture: Callable[[str], bytes]
) -> None:
    client = world.client()
    session = register(client)
    job_id = upload(client, session, load_fixture("malformed.csv")).json()["id"]
    client.post(url(f"/csv/jobs/{job_id}/run"), json={}, headers=csrf(session))

    assert world.app.state.container.process_next_job.execute() is True

    failed = client.get(url(f"/csv/jobs/{job_id}")).json()
    assert failed["status"] == "FAILED"
    assert failed["failure"]["code"] == "MALFORMED_CSV"
    # Le numéro est celui de la première anomalie vue par le lecteur par morceaux (ligne 3 ou 4).
    assert failed["failure"]["message"].startswith("Ligne ")
    assert "champs trouvés" in failed["failure"]["message"]


def test_jobs_of_another_workspace_are_not_found(world: World) -> None:
    alice = world.client()
    alice_session = register(alice, "alice@example.com")
    job_id = upload(alice, alice_session, b"nom\nAlice\n").json()["id"]
    bob = world.client()
    register(bob, "bob@example.com")

    response = bob.get(url(f"/csv/jobs/{job_id}"))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "JOB_NOT_FOUND"


def test_history_is_paginated_with_the_page_contract(world: World) -> None:
    client = world.client()
    session = register(client)
    for name in ("a.csv", "b.csv", "c.csv"):
        upload(client, session, b"nom\nAlice\n", name=name)

    page = client.get(url("/csv/jobs"), params={"page": 1, "pageSize": 2}).json()

    assert set(page) == {"items", "page", "pageSize", "total"}
    assert (page["page"], page["pageSize"], page["total"]) == (1, 2, 3)
    assert len(page["items"]) == 2


def test_only_the_administrator_changes_retention_and_members(world: World) -> None:
    admin = world.client()
    admin_session = register(admin, "admin@example.com")
    analyst = world.client()
    analyst_session = register(analyst, "analyst@example.com")
    # L'analyste quitte son propre espace pour rejoindre celui de l'administrateur.
    world.db.memberships.pop(UUID(analyst_session["user"]["id"]))

    added = admin.post(
        url("/workspace/members"),
        json={"email": "analyst@example.com", "role": "ANALYST"},
        headers=csrf(admin_session),
    )
    assert added.status_code == 201

    forbidden = analyst.patch(
        url("/workspace"), json={"retentionHours": 2}, headers=csrf(analyst_session)
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "ADMIN_REQUIRED"

    updated = admin.patch(
        url("/workspace"), json={"retentionHours": 2}, headers=csrf(admin_session)
    )
    assert updated.status_code == 200
    assert updated.json()["retentionHours"] == 2

    invalid = admin.patch(
        url("/workspace"), json={"retentionHours": 99}, headers=csrf(admin_session)
    )
    assert invalid.status_code == 400
    assert invalid.json()["error"]["code"] == "RETENTION_OUT_OF_RANGE"
