"""Background intake queue for stage-1 checklist updates."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from threading import Condition, Lock

from .information_checklist import ChecklistEngine, InformationChecklist

logger = logging.getLogger(__name__)


@dataclass
class IntakeQueue:
    """Background, parallel intake that keeps the checklist updated while the
    user keeps talking, without blocking and without dropping segments.
    """

    engine: ChecklistEngine
    checklist: InformationChecklist
    # Intake understanding is intentionally ordered.  Segment N should see
    # the checklist changes produced by segment N-1; parallel workers took
    # snapshots too early and could miss slots discovered by earlier speech.
    max_workers: int = 1
    _executor: ThreadPoolExecutor = field(init=False, repr=False)
    _lock: Lock = field(default_factory=Lock, init=False, repr=False)
    _condition: Condition = field(init=False, repr=False)
    _pending: int = field(default=0, init=False, repr=False)
    _submitted: int = field(default=0, init=False, repr=False)
    _completed: int = field(default=0, init=False, repr=False)
    _understood: int = field(default=0, init=False, repr=False)
    _degraded: int = field(default=0, init=False, repr=False)
    _failed: int = field(default=0, init=False, repr=False)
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
            self._pending += 1
            self._submitted += 1
            self._executor.submit(self._process, text, images)

    def pending(self) -> int:
        """Return the number of queued or currently processing segments."""
        with self._condition:
            return self._pending

    def status(self) -> dict[str, int]:
        """Return honest counters for the user-visible intake indicator."""
        with self._condition:
            return {
                "submitted": self._submitted,
                "completed": self._completed,
                "understood": self._understood,
                "degraded": self._degraded,
                "failed": self._failed,
                "pending": self._pending,
            }

    def reset_status(self) -> bool:
        """Reset per-round counters once all earlier work has completed."""
        with self._condition:
            if self._pending:
                return False
            self._submitted = 0
            self._completed = 0
            self._understood = 0
            self._degraded = 0
            self._failed = 0
            return True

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
        """Close the queue without blocking a new task on stale model work."""
        with self._condition:
            self._closed = True
        self._executor.shutdown(wait=False, cancel_futures=True)

    def _process(
        self,
        text: str,
        image_bytes_list: list[bytes],
    ) -> None:
        try:
            # Take the snapshot when this ordered job actually starts, not at
            # submit time.  That makes newly discovered slots available to the
            # next utterance while the user keeps talking.
            with self._condition:
                checklist_snapshot = self.checklist.to_dict()
            delta = self.engine.compute_delta(
                checklist_snapshot,
                text=text,
                image_bytes_list=image_bytes_list,
            )
            with self._condition:
                self.engine.apply_delta(self.checklist, delta)
                self._completed += 1
                if delta.understood:
                    self._understood += 1
                else:
                    self._degraded += 1
        except Exception:  # noqa: BLE001 - one bad segment must not stop intake.
            logger.exception("Failed to process intake segment")
            with self._condition:
                self._failed += 1
        finally:
            with self._condition:
                self._pending -= 1
                self._condition.notify_all()
