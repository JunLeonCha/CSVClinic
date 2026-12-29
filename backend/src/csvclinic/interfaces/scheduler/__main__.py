"""Planificateur de purge (`python -m csvclinic.interfaces.scheduler`), quotidienne (CV-07)."""

from __future__ import annotations

import logging
import signal
import threading
from types import FrameType

from csvclinic.application.processing_use_cases import PurgeExpiredJobs
from csvclinic.bootstrap import build_container
from csvclinic.domain.errors import DomainError
from csvclinic.infrastructure.logging_config import configure_logging
from csvclinic.infrastructure.settings import Settings

logger = logging.getLogger("csvclinic.scheduler")


def main() -> None:
    settings = Settings()
    configure_logging(settings.log_level)
    purge_expired_jobs = build_container(settings).purge_expired_jobs
    stop = threading.Event()

    def request_stop(signum: int, _frame: FrameType | None) -> None:
        logger.info("scheduler.stopping", extra={"signal": signum})
        stop.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    logger.info("scheduler.started", extra={"intervalSeconds": settings.purge_interval_seconds})
    while not stop.is_set():
        _run_once(purge_expired_jobs)
        stop.wait(settings.purge_interval_seconds)
    logger.info("scheduler.stopped")


def _run_once(purge_expired_jobs: PurgeExpiredJobs) -> None:
    try:
        purged = purge_expired_jobs.execute()
        logger.info("scheduler.purge_done", extra={"purged": purged})
    except DomainError as error:
        logger.warning("scheduler.domain_error", extra={"code": error.code})
    except Exception:
        logger.exception("scheduler.purge_error")


if __name__ == "__main__":
    main()
