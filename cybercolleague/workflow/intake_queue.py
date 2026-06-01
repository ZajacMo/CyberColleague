"""Background intake queue for stage-1 checklist updates."""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from threading import Condition, Lock
from typing import Callable

from .information_checklist import ChecklistEngine, InformationChecklist

logger = logging.getLogger(__name__)


@dataclass
class IntakeQueue:
    """Background, parallel intake that keeps the checklist updated while the
    user keeps talking, without blocking and without dropping segments.
    """

    engine: ChecklistEngine
    checklist: InformationChecklist
    max_workers: int = 3
    _executor: ThreadPoolExecutor = field(init=False, repr=False)
    _lock: Lock = field(default_factory=Lock, init=False, repr=False)
    _condition: Condition = field(init=False, repr=False)
    _pending: int = field(default=0, init=False, repr=False)
    _closed: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        self._executor = ThreadPoolExecutor(max_workers=self.max_workers)
        self._condition = Condition(self._lock)

    def submit(self, *, text: str = "", image_bytes_list: list[bytes] | None = None) -> None:
        """Submit one segment for background processing and return immediately."""
        images = list(image_bytes_list or [])
        with self._condition:
            if self._closed:
                raise RuntimeError("intake queue is shut down")
            snapshot = self.checklist.to_dict()
            self._pending += 1
            self._executor.submit(self._process, snapshot, text, images)

    def pending(self) -> int:
        """Return the number of queued or currently processing segments."""
        with self._condition:
            return self._pending

    def drain(
        self,
        *,
        timeout: float | None = None,
        on_progress: Callable[[int, int], None] | None = None,
    ) -> bool:
        """Wait until all currently submitted segments are processed."""
        deadline = None if timeout is None else time.monotonic() + timeout
        with self._condition:
            total = self._pending
            last_done = -1
            while self._pending:
                done = max(0, total - min(self._pending, total))
                if on_progress is not None and done != last_done:
                    on_progress(done, total)
                    last_done = done
                if deadline is None:
                    self._condition.wait()
                    continue
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self._condition.wait(remaining)
            if on_progress is not None and total != last_done:
                on_progress(total, total)
            return True

    def shutdown(self) -> None:
        """Close the queue and wait for already submitted work to finish."""
        with self._condition:
            self._closed = True
        self._executor.shutdown(wait=True)

    def _process(
        self,
        checklist_snapshot: dict,
        text: str,
        image_bytes_list: list[bytes],
    ) -> None:
        try:
            delta = self.engine.compute_delta(
                checklist_snapshot,
                text=text,
                image_bytes_list=image_bytes_list,
            )
            with self._condition:
                self.engine.apply_delta(self.checklist, delta)
        except Exception:  # noqa: BLE001 - one bad segment must not stop intake.
            logger.exception("Failed to process intake segment")
        finally:
            with self._condition:
                self._pending -= 1
                self._condition.notify_all()
