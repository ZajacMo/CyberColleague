"""Background scheduling for proactive observation intake."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from cybercolleague.context import ContextItem

from .observation import ObservationIngestor

logger = logging.getLogger(__name__)


@dataclass
class ObservationScheduler:
    """Periodically poll an observer and ingest new signals into a session.

    Drives ObservationIngestor on an interval so the assistant keeps up with
    the user's screen while they talk, without blocking the conversation.
    """

    ingestor: ObservationIngestor
    interval_seconds: float = 3.0
    on_new_material: Callable[[list[ContextItem]], None] | None = None
    _stop_event: threading.Event = field(default_factory=threading.Event, init=False, repr=False)

    def tick(self) -> list[ContextItem]:
        """Run one poll and ingest cycle, returning newly ingested items."""
        try:
            items = self.ingestor.ingest_once()
            if items and self.on_new_material is not None:
                self.on_new_material(items)
            return items
        except Exception as exc:  # noqa: BLE001 - background schedulers must not crash.
            logger.warning("Observation scheduler tick failed: %s", exc, exc_info=True)
            return []

    def run_forever(
        self,
        *,
        max_ticks: int | None = None,
        sleep_fn: Callable[[float], object] = time.sleep,
    ) -> None:
        """Loop tick() every interval_seconds until stopped or max_ticks is reached."""
        ticks = 0
        while not self._stop_event.is_set():
            if max_ticks is not None and ticks >= max_ticks:
                break
            self.tick()
            ticks += 1
            if max_ticks is not None and ticks >= max_ticks:
                break
            if self._stop_event.is_set():
                break
            sleep_fn(self.interval_seconds)

    def start_background(self) -> threading.Thread:
        """Start run_forever in a daemon thread and return it."""
        self._stop_event.clear()
        thread = threading.Thread(target=self.run_forever, daemon=True)
        thread.start()
        return thread

    def stop(self) -> None:
        """Request the loop to stop after the current cycle."""
        self._stop_event.set()
