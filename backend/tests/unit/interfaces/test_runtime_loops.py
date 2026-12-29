"""Boucles d'exécution et journaux : une erreur ne tue jamais le worker ni le planificateur."""

from __future__ import annotations

import json
import logging

import pytest

from csvclinic.domain.errors import DomainError, ErrorKind
from csvclinic.infrastructure.logging_config import JsonFormatter
from csvclinic.interfaces.scheduler.__main__ import _run_once as scheduler_run_once
from csvclinic.interfaces.worker.__main__ import _run_once as worker_run_once
from csvclinic.observability import request_id_var


class ScriptedJob:
    """Remplace un use case : renvoie ou lève la valeur prévue à chaque appel."""

    def __init__(self, outcome: object) -> None:
        self._outcome = outcome

    def execute(self) -> object:
        if isinstance(self._outcome, BaseException):
            raise self._outcome
        return self._outcome


def test_the_worker_reports_whether_it_processed_a_job() -> None:
    assert worker_run_once(ScriptedJob(True)) is True  # type: ignore[arg-type]
    assert worker_run_once(ScriptedJob(False)) is False  # type: ignore[arg-type]


def test_a_domain_error_in_the_worker_is_logged_and_the_loop_goes_on(
    caplog: pytest.LogCaptureFixture,
) -> None:
    failing = ScriptedJob(DomainError(ErrorKind.UNAVAILABLE, "SERVICE_UNAVAILABLE", "panne"))

    with caplog.at_level(logging.WARNING, logger="csvclinic.worker"):
        assert worker_run_once(failing) is False  # type: ignore[arg-type]

    assert any(record.getMessage() == "worker.domain_error" for record in caplog.records)


def test_an_unexpected_error_in_the_worker_never_stops_the_loop(
    caplog: pytest.LogCaptureFixture,
) -> None:
    broken = ScriptedJob(RuntimeError("bug"))

    with caplog.at_level(logging.ERROR, logger="csvclinic.worker"):
        assert worker_run_once(broken) is False  # type: ignore[arg-type]

    assert any(record.getMessage() == "worker.loop_error" for record in caplog.records)


def test_a_failed_purge_is_logged_and_the_scheduler_keeps_running(
    caplog: pytest.LogCaptureFixture,
) -> None:
    class BrokenPurge:
        def execute(self) -> int:
            raise RuntimeError("base injoignable")

    with caplog.at_level(logging.ERROR, logger="csvclinic.scheduler"):
        scheduler_run_once(BrokenPurge())  # type: ignore[arg-type]

    assert any(record.getMessage() == "scheduler.purge_error" for record in caplog.records)


def test_the_json_formatter_emits_one_structured_line_with_the_request_id() -> None:
    formatter = JsonFormatter()
    record = logging.LogRecord(
        name="csvclinic.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="job.completed %s",
        args=("abc",),
        exc_info=None,
    )
    record.job_id = "job-1"
    token = request_id_var.set("req-42")
    try:
        line = formatter.format(record)
    finally:
        request_id_var.reset(token)

    payload = json.loads(line)
    assert payload["message"] == "job.completed abc"
    assert payload["level"] == "INFO"
    assert payload["requestId"] == "req-42"
    assert payload["job_id"] == "job-1"
    assert "pathname" not in payload
