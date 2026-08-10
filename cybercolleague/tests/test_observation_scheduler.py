"""Tests for scheduled proactive observation intake."""

from __future__ import annotations

import time

from cybercolleague.context import (
    ContextSource,
    FakeObserver,
    IntakeDepth,
    ObservedSignal,
    Observer,
)
from cybercolleague.workflow import ObservationIngestor, ObservationScheduler, WorkflowSession


def make_scheduler(
    observer: Observer,
    *,
    on_new_material=None,
    interval_seconds: float = 0.001,
) -> ObservationScheduler:
    """Build a scheduler around a fresh workflow session."""
    session = WorkflowSession()
    ingestor = ObservationIngestor(session=session, observer=observer)
    return ObservationScheduler(
        ingestor=ingestor,
        interval_seconds=interval_seconds,
        on_new_material=on_new_material,
    )


class RaisingObserver(Observer):
    """Observer that fails on every poll."""

    def poll(self) -> list[ObservedSignal]:
        """Raise a deterministic poll error."""
        raise RuntimeError("poll failed")


class TestObservationScheduler:
    """Test periodic observation orchestration."""

    def test_tick_records_glanced_material_and_calls_callback(self):
        """Test one tick ingests new material and notifies subscribers."""
        callbacks: list[list[object]] = []
        scheduler = make_scheduler(
            FakeObserver(
                [
                    ObservedSignal(
                        source=ContextSource.SCREEN,
                        title="Screen",
                        snippet="IDE shows a failing test.",
                    )
                ]
            ),
            on_new_material=callbacks.append,
        )

        items = scheduler.tick()
        unstudied = scheduler.ingestor.session.context.get_unstudied_material()

        assert len(items) == 1
        assert items[0].source == ContextSource.SCREEN
        assert items[0].depth == IntakeDepth.GLANCED
        assert items[0].content == "IDE shows a failing test."
        assert unstudied == items
        assert callbacks == [items]

    def test_tick_returns_empty_for_deduplicated_signal(self):
        """Test repeated signals are deduplicated by the ingestor."""
        scheduler = make_scheduler(
            FakeObserver(
                batches=[
                    [{"title": "paper.pdf", "uri_or_path": "/research/paper.pdf"}],
                    [{"title": "paper.pdf", "uri_or_path": "/research/paper.pdf"}],
                ]
            )
        )

        first = scheduler.tick()
        second = scheduler.tick()

        assert len(first) == 1
        assert second == []

    def test_run_forever_stops_after_max_ticks_without_real_sleep(self):
        """Test finite runs use injectable sleep between ticks only."""
        sleeps: list[float] = []
        scheduler = make_scheduler(
            FakeObserver(batches=[[{"title": "one"}], [{"title": "two"}], [{"title": "three"}]]),
            interval_seconds=2.5,
        )

        scheduler.run_forever(max_ticks=3, sleep_fn=sleeps.append)

        assert sleeps == [2.5, 2.5]

    def test_tick_swallows_observer_errors(self):
        """Test a bad observer cycle does not escape from tick."""
        scheduler = make_scheduler(RaisingObserver())

        assert scheduler.tick() == []

    def test_start_background_thread_stops_cleanly(self):
        """Test a daemon scheduler thread can be stopped."""
        scheduler = make_scheduler(FakeObserver(batches=[[], [], []]), interval_seconds=0.001)

        thread = scheduler.start_background()
        time.sleep(0.005)
        scheduler.stop()
        thread.join(timeout=1.0)

        assert thread.daemon is True
        assert not thread.is_alive()
