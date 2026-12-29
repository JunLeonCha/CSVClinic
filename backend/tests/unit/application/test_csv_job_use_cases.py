"""Use cases des jobs CSV côté utilisateur : import, isolation, aperçu, lancement, export."""

from __future__ import annotations

import io
from collections.abc import Callable
from datetime import timedelta
from uuid import UUID

import pytest

from csvclinic.application.access import Principal
from csvclinic.application.csv_job_use_cases import PREVIEW_ROWS
from csvclinic.application.identity_use_cases import SessionView
from csvclinic.domain.cleaning.job import CsvJob, JobStatus
from csvclinic.domain.cleaning.options import CleaningOptions
from csvclinic.domain.errors import DomainError, ErrorKind
from csvclinic.domain.workspace.value_objects import Role
from tests.unit.application.stack import Stack

CSV = b"nom,ville\nAlice,Paris\nBob,Lyon\n"
UUID_ZERO = UUID(int=0)  # identifiant qui n'existe dans aucun espace
Fixture = Callable[[str], bytes]


def upload(
    stack: Stack, principal: Principal, data: bytes = CSV, name: str = "clients.csv"
) -> CsvJob:
    return stack.upload_csv().execute(principal, original_filename=name, source=io.BytesIO(data))


def download_bytes(stack: Stack, principal: Principal, job_id: UUID) -> bytes:
    exported = stack.download_csv_job().execute(principal, job_id=job_id)
    return b"".join(exported.chunks)


def admin_and_analyst(stack: Stack) -> tuple[Principal, Principal]:
    admin_view = stack.sign_up("admin@example.com")
    analyst_view = stack.sign_up("analyst@example.com")
    stack.detach_from_workspace(analyst_view)
    admin = stack.principal_for(admin_view)
    stack.add_member().execute(admin, email="analyst@example.com", role=Role.ANALYST)
    return admin, stack.principal_for(analyst_view)


def test_upload_streams_the_file_into_storage_and_profiles_it() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())

    job = upload(stack, admin)

    assert job.status is JobStatus.UPLOADED
    assert job.profile.delimiter == ","
    assert job.profile.has_header is True
    assert job.profile.row_count == 2
    assert job.input_size_bytes == len(CSV)
    assert stack.storage.read_bytes(job.input_key) == CSV
    assert job.expires_at == stack.clock.current + timedelta(hours=24)


def test_a_semicolon_file_is_profiled_with_its_delimiter(load_fixture: Fixture) -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())

    job = upload(stack, admin, data=load_fixture("semicolon.csv"), name="semicolon.csv")

    assert job.profile.delimiter == ";"
    assert job.profile.column_count == 3
    assert job.profile.row_count == 2


@pytest.mark.parametrize("name", ["clients.xlsx", "clients", "clients.csv.exe"])
def test_only_csv_extensions_are_accepted(name: str) -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())

    with pytest.raises(DomainError) as info:
        upload(stack, admin, name=name)

    assert info.value.code == "INVALID_EXTENSION"
    assert stack.db.jobs == {}


def test_files_above_the_size_limit_are_refused_and_leave_nothing_behind() -> None:  # CA-02
    stack = Stack(max_upload_bytes=10)
    admin = stack.principal_for(stack.sign_up())

    with pytest.raises(DomainError) as info:
        upload(stack, admin, data=b"nom\n" + b"x" * 10)

    assert info.value.code == "FILE_TOO_LARGE"
    assert info.value.kind is ErrorKind.PAYLOAD_TOO_LARGE
    assert stack.db.jobs == {}
    assert stack.storage.files == {}


def test_files_above_the_row_limit_are_refused() -> None:
    stack = Stack(max_rows=2)
    admin = stack.principal_for(stack.sign_up())

    with pytest.raises(DomainError) as info:
        upload(stack, admin, data=b"nom\na\nb\nc\n")

    assert info.value.code == "ROW_LIMIT_EXCEEDED"
    assert stack.storage.files == {}


def test_an_empty_file_is_refused(load_fixture: Fixture) -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())

    with pytest.raises(DomainError) as info:
        upload(stack, admin, data=load_fixture("empty.csv"))

    assert info.value.code == "EMPTY_FILE"


def test_a_malformed_file_is_accepted_and_its_row_count_left_unknown() -> None:  # CA-03
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())

    job = upload(stack, admin, data=b"a,b,c\n1,2,3\n4,5\n")

    assert job.status is JobStatus.UPLOADED
    assert job.profile.row_count is None


def test_a_user_outside_any_workspace_cannot_upload() -> None:
    stack = Stack()
    view = stack.sign_up()
    stack.detach_from_workspace(view)

    with pytest.raises(DomainError) as info:
        upload(stack, stack.principal_for(view))

    assert info.value.code == "NO_WORKSPACE"


def test_uploads_are_rate_limited_per_user() -> None:
    stack = Stack(upload_rate_limit=2)
    admin = stack.principal_for(stack.sign_up())
    upload(stack, admin)
    upload(stack, admin)

    with pytest.raises(DomainError) as info:
        upload(stack, admin)

    assert info.value.kind is ErrorKind.RATE_LIMITED


def test_jobs_are_only_listed_inside_the_workspace() -> None:
    stack = Stack()
    alice = stack.principal_for(stack.sign_up("alice@example.com"))
    bob = stack.principal_for(stack.sign_up("bob@example.com"))
    alice_job = upload(stack, alice)
    upload(stack, bob)

    jobs, total = stack.list_csv_jobs().execute(alice, status=None, offset=0, limit=20)

    assert total == 1
    assert [job.id for job in jobs] == [alice_job.id]


def test_a_job_of_another_workspace_is_reported_as_not_found() -> None:
    stack = Stack()
    alice = stack.principal_for(stack.sign_up("alice@example.com"))
    bob = stack.principal_for(stack.sign_up("bob@example.com"))
    job = upload(stack, alice)

    with pytest.raises(DomainError) as info:
        stack.get_csv_job().execute(bob, job_id=job.id)

    assert info.value.code == "JOB_NOT_FOUND"


def test_a_user_outside_any_workspace_sees_no_resource() -> None:
    stack = Stack()
    view: SessionView = stack.sign_up()
    job = upload(stack, stack.principal_for(view))
    stack.detach_from_workspace(view)
    outsider = stack.principal_for(view)

    jobs, total = stack.list_csv_jobs().execute(outsider, status=None, offset=0, limit=20)

    assert (jobs, total) == ([], 0)
    with pytest.raises(DomainError) as info:
        stack.get_csv_job().execute(outsider, job_id=job.id)
    assert info.value.code == "NOT_FOUND"


def test_expired_jobs_disappear_from_history_and_lookups() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())
    job = upload(stack, admin)

    stack.clock.advance(timedelta(hours=24))

    assert stack.list_csv_jobs().execute(admin, status=None, offset=0, limit=20) == ([], 0)
    with pytest.raises(DomainError):
        stack.get_csv_job().execute(admin, job_id=job.id)


def test_the_preview_shows_at_most_twenty_data_rows_under_the_header() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())
    data = b"nom,valeur\n" + b"".join(f"ligne{index},{index}\n".encode() for index in range(30))
    job = upload(stack, admin, data=data)

    preview = stack.preview_csv_job().execute(admin, job_id=job.id)

    assert preview.columns == ("nom", "valeur")
    assert len(preview.rows) == PREVIEW_ROWS
    assert preview.rows[0] == ("ligne0", "0")
    assert preview.row_count == 30


def test_the_preview_names_columns_when_there_is_no_header() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())
    job = upload(stack, admin, data=b"1,2\n3,4\n")

    preview = stack.preview_csv_job().execute(admin, job_id=job.id)

    assert preview.has_header is False
    assert preview.columns == ("Colonne 1", "Colonne 2")
    assert preview.rows == (("1", "2"), ("3", "4"))


def test_a_job_is_queued_once_with_its_options_frozen() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())
    job = upload(stack, admin)
    options = CleaningOptions(trim_values=False)

    queued = stack.run_csv_job().execute(admin, job_id=job.id, options=options)

    assert queued.status is JobStatus.QUEUED
    assert queued.options == options
    assert queued.rules_source is None
    with pytest.raises(DomainError) as info:
        stack.run_csv_job().execute(admin, job_id=job.id, options=CleaningOptions())
    assert info.value.code == "INVALID_STATE"
    assert stack.db.jobs[job.id].options == options


def test_a_job_run_with_a_profile_records_the_profile_and_its_version() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())
    profile = stack.create_profile().execute(admin, name="CRM", options=CleaningOptions())
    job = upload(stack, admin)

    queued = stack.run_csv_job().execute(
        admin, job_id=job.id, options=CleaningOptions(), profile_id=profile.id
    )

    assert queued.rules_source is not None
    assert queued.rules_source.profile_name == "CRM"
    assert queued.rules_source.profile_version == 1


def test_a_run_citing_an_older_version_must_apply_exactly_that_version() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())
    profile = stack.create_profile().execute(admin, name="CRM", options=CleaningOptions())
    stack.revise_profile().execute(
        admin,
        profile_id=profile.id,
        name="CRM",
        options=CleaningOptions(trim_values=False),
    )
    job = upload(stack, admin)

    with pytest.raises(DomainError) as mismatch:
        stack.run_csv_job().execute(
            admin,
            job_id=job.id,
            options=CleaningOptions(),
            profile_id=profile.id,
            profile_version=2,
        )
    assert mismatch.value.code == "RULES_MISMATCH"

    queued = stack.run_csv_job().execute(
        admin,
        job_id=job.id,
        options=CleaningOptions(),
        profile_id=profile.id,
        profile_version=1,
    )
    assert queued.rules_source is not None
    assert queued.rules_source.profile_version == 1


def test_run_refuses_unknown_profiles_and_orphan_versions() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())
    job = upload(stack, admin)

    with pytest.raises(DomainError) as unknown:
        stack.run_csv_job().execute(
            admin, job_id=job.id, options=CleaningOptions(), profile_id=UUID_ZERO
        )
    assert unknown.value.code == "PROFILE_NOT_FOUND"

    with pytest.raises(DomainError) as orphan:
        stack.run_csv_job().execute(
            admin, job_id=job.id, options=CleaningOptions(), profile_version=1
        )
    assert orphan.value.code == "PROFILE_REQUIRED"


def test_the_export_is_only_downloadable_once_the_job_is_completed() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())
    job = upload(stack, admin)
    stack.run_csv_job().execute(admin, job_id=job.id, options=CleaningOptions())

    with pytest.raises(DomainError) as info:
        stack.download_csv_job().execute(admin, job_id=job.id)
    assert info.value.code == "JOB_NOT_READY"

    assert stack.process_next_job().execute() is True
    exported = stack.download_csv_job().execute(admin, job_id=job.id)
    assert exported.filename == "clients-clean.csv"
    assert exported.size == len(b"".join(exported.chunks))


def test_the_export_starts_with_a_utf8_bom() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())
    job = upload(stack, admin)
    stack.run_csv_job().execute(admin, job_id=job.id, options=CleaningOptions())
    stack.process_next_job().execute()

    assert download_bytes(stack, admin, job.id).startswith(b"\xef\xbb\xbf")


def test_an_expired_download_link_stops_working() -> None:  # CA-04
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())
    job = upload(stack, admin)
    stack.run_csv_job().execute(admin, job_id=job.id, options=CleaningOptions())
    stack.process_next_job().execute()
    download_bytes(stack, admin, job.id)

    stack.clock.advance(timedelta(hours=24))

    with pytest.raises(DomainError) as info:
        stack.download_csv_job().execute(admin, job_id=job.id)
    assert info.value.code == "JOB_NOT_FOUND"


def test_an_analyst_deletes_only_their_own_jobs() -> None:
    stack = Stack()
    admin, analyst = admin_and_analyst(stack)
    admin_job = upload(stack, admin)

    with pytest.raises(DomainError) as info:
        stack.delete_csv_job().execute(analyst, job_id=admin_job.id)
    assert info.value.code == "ACTION_NOT_ALLOWED"

    own_job = upload(stack, analyst)
    stack.delete_csv_job().execute(analyst, job_id=own_job.id)
    assert own_job.id not in stack.db.jobs


def test_deleting_a_job_removes_its_files_and_row() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())
    job = upload(stack, admin)
    stack.run_csv_job().execute(admin, job_id=job.id, options=CleaningOptions())
    stack.process_next_job().execute()

    stack.delete_csv_job().execute(admin, job_id=job.id)

    assert job.id not in stack.db.jobs
    assert stack.storage.files == {}


def test_a_job_under_an_active_lease_cannot_be_deleted() -> None:
    stack = Stack()
    admin = stack.principal_for(stack.sign_up())
    job = upload(stack, admin)
    stack.run_csv_job().execute(admin, job_id=job.id, options=CleaningOptions())
    stored = stack.db.jobs[job.id]
    stored.claim(stack.clock.current, lease=stack.lease, max_attempts=3)
    stack.db.jobs[job.id] = stored

    with pytest.raises(DomainError) as info:
        stack.delete_csv_job().execute(admin, job_id=job.id)

    assert info.value.code == "JOB_LOCKED"
