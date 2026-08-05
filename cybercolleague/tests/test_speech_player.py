"""Tests for queued speech playback."""

from __future__ import annotations

import threading
import time

from cybercolleague.voice.speech_player import SpeechPlayer
from cybercolleague.voice.tts import TextToSpeech


class FakeTTS(TextToSpeech):
    def __init__(
        self,
        *,
        synth_delay: float = 0.0,
        play_delay: float = 0.0,
        failures: set[str] | None = None,
    ) -> None:
        self.synth_delay = synth_delay
        self.play_delay = play_delay
        self.failures = failures or set()
        self.synthesized: list[str] = []
        self.played: list[str] = []
        self._lock = threading.Lock()

    def speak(self, text: str) -> bool:
        path = self.synthesize(text)
        return self.play_file(path) if path is not None else False

    def synthesize(self, text: str) -> str | None:
        time.sleep(self.synth_delay)
        with self._lock:
            self.synthesized.append(text)
        if text in self.failures:
            return None
        return f"/tmp/{text}.mp3"

    def play_file(self, path: str) -> bool:
        time.sleep(self.play_delay)
        with self._lock:
            self.played.append(path)
        return True


def test_speech_player_plays_in_enqueue_order():
    """Test playback preserves enqueue order."""
    tts = FakeTTS(synth_delay=0.01)
    player = SpeechPlayer(tts, lookahead=3)
    try:
        for text in ["one", "two", "three"]:
            player.enqueue(text)

        assert player.wait_idle(1.0)
        assert tts.played == ["/tmp/one.mp3", "/tmp/two.mp3", "/tmp/three.mp3"]
    finally:
        player.shutdown()


def test_speech_player_synthesizes_ahead_in_parallel():
    """Test look-ahead synthesis reduces total queue latency."""
    tts = FakeTTS(synth_delay=0.05, play_delay=0.01)
    player = SpeechPlayer(tts, lookahead=4)
    started_at = time.perf_counter()
    try:
        for text in ["one", "two", "three", "four"]:
            player.enqueue(text)

        assert player.wait_idle(1.0)
    finally:
        player.shutdown()
    elapsed = time.perf_counter() - started_at

    assert elapsed < 0.18
    assert tts.played == [
        "/tmp/one.mp3",
        "/tmp/two.mp3",
        "/tmp/three.mp3",
        "/tmp/four.mp3",
    ]


def test_speech_player_skips_failed_synthesis():
    """Test failed synthesis does not block later playback."""
    tts = FakeTTS(failures={"two"})
    player = SpeechPlayer(tts, lookahead=3)
    try:
        for text in ["one", "two", "three"]:
            player.enqueue(text)

        assert player.wait_idle(1.0)
        assert tts.played == ["/tmp/one.mp3", "/tmp/three.mp3"]
    finally:
        player.shutdown()


def test_speech_player_enqueue_returns_immediately():
    """Test enqueue does not wait for synthesis."""
    tts = FakeTTS(synth_delay=0.2)
    player = SpeechPlayer(tts, lookahead=1)
    try:
        started_at = time.perf_counter()
        player.enqueue("slow")
        elapsed = time.perf_counter() - started_at

        assert elapsed < 0.05
    finally:
        player.shutdown()


def test_speech_player_shutdown_stops_cleanly():
    """Test shutdown can be called after queued playback completes."""
    tts = FakeTTS()
    player = SpeechPlayer(tts, lookahead=2)
    player.enqueue("one")

    assert player.wait_idle(1.0)
    player.shutdown()
    player.shutdown()
