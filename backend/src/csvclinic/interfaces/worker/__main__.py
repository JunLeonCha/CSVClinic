"""Worker : `python -m csvclinic.interfaces.worker`. Traite les jobs en file, un par un."""

from __future__ import annotations

import logging
import signal
import threading
from types import FrameType

from csvclinic.application.processing_use_cases import ProcessNextCsvJob
from csvclinic.bootstrap import build_container
from csvclinic.domain.errors import DomainError
from csvclinic.infrastructure.logging_config import configure_logging
from csvclinic.infrastructure.settings import Settings

logger = logging.getLogger("csvclinic.worker")


def main() -> None:
    settings = Settings()
    configure_logging(settings.log_level)
    process_next_job = build_container(settings).process_next_job
    stop = threading.Event()

    def request_stop(signum: int, _frame: FrameType | None) -> None:
        logger.info("worker.stopping", extra={"signal": signum})
        stop.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    logger.info("worker.started")
    while not stop.is_set():
        if not _run_once(process_next_job):
            stop.wait(settings.worker_poll_seconds)
    logger.info("worker.stopped")


def _run_once(process_next_job: ProcessNextCsvJob) -> bool:
    """Retourne True si un job a été pris en charge. Une erreur ne tue jamais la boucle."""
    try:
        return process_next_job.execute()
    except DomainError as error:
        logger.warning("worker.domain_error", extra={"code": error.code})
    except Exception:
        logger.exception("worker.loop_error")
    return False


if __name__ == "__main__":
    main()
