"""Queued speech playback with look-ahead synthesis."""

from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field

from cybercolleague.voice.tts import TextToSpeech

logger = logging.getLogger(__name__)


@dataclass
class SpeechPlayer:
    """Speak queued sentences with look-ahead synthesis and in-order playback.

    Synthesis runs ahead in a small thread pool so later sentences are ready
    before their turn; one playback thread plays them strictly in enqueue order.
    """

    tts: TextToSpeech
    lookahead: int = 3
    _condition: threading.Condition = field(init=False, repr=False)
    _executor: ThreadPoolExecutor = field(init=False, repr=False)
    _playback_thread: threading.Thread = field(init=False, repr=False)
    _futures: dict[int, Future[str | None]] = field(default_factory=dict, init=False, repr=False)
    _next_sequence: int = field(default=0, init=False, repr=False)
    _next_to_play: int = field(default=0, init=False, repr=False)
    _last_enqueued: int = field(default=-1, init=False, repr=False)
    _shutdown: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        workers = max(1, int(self.lookahead))
        self.lookahead = workers
        self._condition = threading.Condition()
        self._executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="speech-synth")
        self._playback_thread = threading.Thread(
            target=self._playback_loop,
            name="speech-playback",
            daemon=True,
        )
        self._playback_thread.start()

    def enqueue(self, text: str) -> None:
        """Queue one sentence for background synthesis and ordered playback."""
        normalized = text.strip()
        if not normalized:
            return
        with self._condition:
            if self._shutdown:
                return
            sequence = self._next_sequence
            self._next_sequence += 1
            self._last_enqueued = sequence
            future = self._executor.submit(self._synthesize, normalized)
            self._futures[sequence] = future
            self._condition.notify_all()

    def wait_idle(self, timeout: float | None = None) -> bool:
        """Wait until all currently queued sentences have finished playback."""
        deadline = None if timeout is None else time.monotonic() + timeout
        with self._condition:
            while not self._is_idle_locked():
                if timeout is None:
                    self._condition.wait()
                    continue
                remaining = deadline - time.monotonic() if deadline is not None else 0
                if remaining <= 0:
                    return False
                self._condition.wait(remaining)
            return True

    def shutdown(self) -> None:
        """Stop the playback thread and synthesis pool."""
        with self._condition:
            if self._shutdown:
                return
            self._shutdown = True
            for future in self._futures.values():
                future.cancel()
            self._condition.notify_all()
        self._executor.shutdown(wait=False, cancel_futures=True)
        self._playback_thread.join(timeout=1.0)

    def _synthesize(self, text: str) -> str | None:
        try:
            return self.tts.synthesize(text)
        except Exception:  # noqa: BLE001 - speech must never break the caller.
            logger.debug("speech synthesis failed", exc_info=True)
            return None

    def _playback_loop(self) -> None:
        while True:
            future = self._next_future()
            if future is None:
                return
            path = self._future_result(future)
            if path:
                try:
                    self.tts.play_file(path)
                except Exception:  # noqa: BLE001 - speech must never break the caller.
                    logger.debug("speech playback failed", exc_info=True)
            with self._condition:
                self._futures.pop(self._next_to_play, None)
                self._next_to_play += 1
                self._condition.notify_all()

    def _next_future(self) -> Future[str | None] | None:
        with self._condition:
            while self._next_to_play not in self._futures:
                if self._shutdown:
                    return None
                self._condition.wait()
            return self._futures[self._next_to_play]

    def _future_result(self, future: Future[str | None]) -> str | None:
        while True:
            if self._shutdown:
                future.cancel()
                return None
            if future.done():
                try:
                    return future.result()
                except Exception:  # noqa: BLE001 - synthesize wrapper should catch, but be defensive.
                    logger.debug("speech synthesis future failed", exc_info=True)
                    return None
            with self._condition:
                self._condition.wait(0.02)

    def _is_idle_locked(self) -> bool:
        return self._next_to_play > self._last_enqueued and not self._futures
