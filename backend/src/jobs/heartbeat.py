"""
#############################################################################
### Heartbeat thread
###
### @file heartbeat.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Updates `jobs.heartbeat_at` every few seconds while a job runs. The thread opens
its own database session (sessions are never shared across threads).
"""

#Native imports
import threading
from typing import Callable

#Third-party imports
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.jobs import queue
from src.utils.custom_logger import log_handler


class HeartbeatThread:
    """Context manager that beats for one job."""

    def __init__(self, session_factory: Callable[[], DbSession], job_id: str,
                 interval_seconds: float = queue.HEARTBEAT_SECONDS):
        self._factory = session_factory
        self._job_id = job_id
        self._interval = interval_seconds
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name=f"heartbeat-{job_id}", daemon=True)

    def _loop(self) -> None:
        while not self._stop.wait(self._interval):
            try:
                with self._factory() as db:
                    queue.heartbeat(db, self._job_id)
            except Exception as exc:  # pylint: disable=broad-exception-caught
                log_handler.error(f"Heartbeat failed job_id={self._job_id} error={type(exc).__name__}")

    def __enter__(self) -> "HeartbeatThread":
        self._thread.start()
        return self

    def __exit__(self, *_exc) -> None:
        self._stop.set()
        self._thread.join(timeout=self._interval + 1)
