"""Agrégat CsvJob : transitions, bail et tentatives (reprise après crash), expiration (CV-07)."""

from __future__ import annotations

from datetime import timedelta
from uuid import UUID

import pytest

from csvclinic.domain.cleaning.csv_format import InputProfile
from csvclinic.domain.cleaning.job import CsvJob, JobFailure, JobStatus
from csvclinic.domain.cleaning.options import CleaningOptions
from csvclinic.domain.cleaning.report import CleaningReport
from csvclinic.domain.errors import DomainError
from csvclinic.domain.workspace.value_objects import RetentionPolicy
from tests.fakes import T0

LEASE = timedelta(minutes=5)
MAX_ATTEMPTS = 3
REPORT = CleaningReport(
    rows_in=3, rows_out=2, duplicates_removed=1, cells_modified=0, formula_escaped_cells=0
)


def new_job(original_filename: str = "clients.csv") -> CsvJob:
    return CsvJob.upload(
        job_id=UUID(int=1),
        workspace_id=UUID(int=2),
        created_by=UUID(int=3),
        original_filename=original_filename,
        input_key="job/input.csv",
        input_size_bytes=120,
        input_sha256="0" * 64,
        profile=InputProfile(delimiter=",", has_header=True, column_count=2, row_count=2),
        now=T0,
        retention=RetentionPolicy(24),
    )


def queued_job() -> CsvJob:
    job = new_job()
    job.queue(CleaningOptions(), T0)
    return job


def test_upload_expires_after_the_workspace_retention() -> None:
    job = new_job()

    assert job.status is JobStatus.UPLOADED
    assert job.expires_at == T0 + timedelta(hours=24)
    assert job.attempts == 0


def test_queue_is_only_allowed_once_from_uploaded() -> None:
    job = queued_job()

    assert job.status is JobStatus.QUEUED
    with pytest.raises(DomainError) as info:
        job.queue(CleaningOptions(), T0)
    assert info.value.code == "INVALID_STATE"


def test_claim_moves_the_job_to_processing_and_counts_the_attempt() -> None:
    job = queued_job()

    assert job.claim(T0, lease=LEASE, max_attempts=MAX_ATTEMPTS) is True

    assert job.status is JobStatus.PROCESSING
    assert job.attempts == 1
    assert job.locked_at == T0


def test_an_active_lease_cannot_be_claimed_by_another_worker() -> None:
    job = queued_job()
    job.claim(T0, lease=LEASE, max_attempts=MAX_ATTEMPTS)

    with pytest.raises(DomainError):
        job.claim(T0 + timedelta(minutes=1), lease=LEASE, max_attempts=MAX_ATTEMPTS)


def test_an_expired_lease_is_reclaimed_after_a_crash() -> None:
    job = queued_job()
    job.claim(T0, lease=LEASE, max_attempts=MAX_ATTEMPTS)

    later = T0 + LEASE
    assert job.is_claimable_at(later, lease=LEASE) is True
    assert job.claim(later, lease=LEASE, max_attempts=MAX_ATTEMPTS) is True
    assert job.attempts == 2


def test_claim_fails_the_job_once_attempts_are_exhausted() -> None:
    job = queued_job()
    job.attempts = MAX_ATTEMPTS

    claimed = job.claim(T0, lease=LEASE, max_attempts=MAX_ATTEMPTS)

    assert claimed is False
    assert job.status is JobStatus.FAILED
    assert job.failure is not None
    assert job.failure.code == "MAX_ATTEMPTS_EXCEEDED"


def test_an_expired_job_is_never_claimable() -> None:
    job = queued_job()

    assert job.is_claimable_at(job.expires_at, lease=LEASE) is False


def test_a_stale_worker_loses_the_right_to_finish_the_job() -> None:
    job = queued_job()
    job.claim(T0, lease=LEASE, max_attempts=MAX_ATTEMPTS)
    job.claim(T0 + LEASE, lease=LEASE, max_attempts=MAX_ATTEMPTS)

    assert job.owns_attempt(1) is False
    assert job.owns_attempt(2) is True


def test_complete_stores_the_output_and_the_report() -> None:
    job = queued_job()
    job.claim(T0, lease=LEASE, max_attempts=MAX_ATTEMPTS)

    job.complete("job/output.csv", REPORT, T0)

    assert job.status is JobStatus.COMPLETED
    assert job.output_key == "job/output.csv"
    assert job.report == REPORT
    assert job.locked_at is None
    assert job.ensure_downloadable() == "job/output.csv"


def test_complete_requires_a_processing_job() -> None:
    with pytest.raises(DomainError) as info:
        queued_job().complete("job/output.csv", REPORT, T0)
    assert info.value.code == "INVALID_STATE"


def test_fail_is_refused_for_an_uploaded_job() -> None:
    with pytest.raises(DomainError):
        new_job().fail(JobFailure("MALFORMED_CSV", "x"), T0)


def test_requeue_or_fail_retries_while_budget_remains() -> None:
    job = queued_job()
    job.claim(T0, lease=LEASE, max_attempts=2)

    job.requeue_or_fail(JobFailure("INTERNAL_ERROR", "x"), T0, max_attempts=2)
    assert job.status is JobStatus.QUEUED
    assert job.locked_at is None

    job.claim(T0, lease=LEASE, max_attempts=2)
    job.requeue_or_fail(JobFailure("INTERNAL_ERROR", "x"), T0, max_attempts=2)
    assert job.status is JobStatus.FAILED
    assert job.failure is not None
    assert job.failure.code == "INTERNAL_ERROR"


def test_a_job_under_an_active_lease_cannot_be_deleted() -> None:
    job = queued_job()
    job.claim(T0, lease=LEASE, max_attempts=MAX_ATTEMPTS)

    with pytest.raises(DomainError) as info:
        job.ensure_deletable(T0 + timedelta(seconds=10), lease=LEASE)
    assert info.value.code == "JOB_LOCKED"

    job.ensure_deletable(T0 + LEASE, lease=LEASE)


def test_only_a_completed_job_can_be_downloaded() -> None:
    with pytest.raises(DomainError) as info:
        queued_job().ensure_downloadable()
    assert info.value.code == "JOB_NOT_READY"


def test_export_filename_is_sanitized_and_keeps_no_path() -> None:
    assert new_job("Clients 2026 (final).CSV").export_filename == "Clients_2026_final-clean.csv"
    assert new_job("../../etc/passwd.csv").export_filename == "etc_passwd-clean.csv"
    assert new_job("export").export_filename == "export-clean.csv"


def test_the_user_choice_for_the_header_overrides_the_detection() -> None:
    job = new_job()
    assert job.effective_has_header() is True

    job.options = CleaningOptions(has_header=False)

    assert job.effective_has_header() is False
