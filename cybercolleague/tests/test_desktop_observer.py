"""Tests for DesktopObserver semantic desktop event tracking."""

from __future__ import annotations

from typing import Any

from cybercolleague.context.desktop_observer import (
    DesktopEvent,
    DesktopEventType,
    DesktopObserver,
)
from cybercolleague.context.observer import ObservedSignal


class StubDesktopObserver(DesktopObserver):
    """DesktopObserver with mocked macOS subprocess calls for deterministic tests."""

    def __init__(
        self,
        *,
        app_info: dict[str, str] | None = None,
        browser_url: str | None = None,
        capture_bytes: bytes | None = None,
        **kwargs: Any,
    ) -> None:
        kwargs.setdefault("enable_semantic", True)
        kwargs.setdefault("enable_screen_capture", True)
        self._stub_app_info = app_info or {}
        self._stub_browser_url = browser_url
        self._stub_capture_bytes = capture_bytes
        self._semantic_calls = 0
        self._browser_calls = 0
        super().__init__(**kwargs)

    def _get_active_app_info(self) -> dict[str, str]:
        self._semantic_calls += 1
        return self._stub_app_info

    def _get_browser_url(self, app_name: str) -> str | None:
        self._browser_calls += 1
        return self._stub_browser_url

    def _capture_bytes(self) -> bytes:
        if self._stub_capture_bytes is not None:
            return self._stub_capture_bytes
        return b""


class TestDesktopEvent:
    """Test DesktopEvent data model."""

    def test_summary_line_includes_app_and_event_type(self) -> None:
        event = DesktopEvent(
            event_type=DesktopEventType.APP_SWITCH,
            application="Google Chrome",
        )
        line = event.to_summary_line()
        assert "Google Chrome" in line
        assert "switched" in line

    def test_summary_line_url_event_includes_url(self) -> None:
        event = DesktopEvent(
            event_type=DesktopEventType.URL_CHANGED,
            application="Google Chrome",
            url="https://github.com",
        )
        line = event.to_summary_line()
        assert "https://github.com" in line

    def test_serialization_round_trip(self) -> None:
        event = DesktopEvent(
            event_type=DesktopEventType.FILE_OPENED,
            application="Preview",
            window_title="paper.pdf",
            file_path="/Users/test/paper.pdf",
            confidence=0.8,
        )
        restored = DesktopEvent.from_dict(event.to_dict())
        assert restored.event_type == DesktopEventType.FILE_OPENED
        assert restored.application == "Preview"
        assert restored.file_path == "/Users/test/paper.pdf"
        assert restored.confidence == 0.8


class TestDesktopObserver:
    """Test DesktopObserver semantic polling."""

    def test_detects_app_switch_on_first_poll(self) -> None:
        observer = StubDesktopObserver(
            app_info={"name": "Google Chrome", "bundle_id": "com.google.Chrome", "title": ""},
        )
        signals = observer.poll()
        assert len(signals) >= 1
        app_signals = [
            s
            for s in signals
            if s.metadata.get("desktop_event_type") == DesktopEventType.APP_SWITCH.value
        ]
        assert len(app_signals) == 1
        assert app_signals[0].metadata["application"] == "Google Chrome"

    def test_no_app_switch_when_app_unchanged(self) -> None:
        observer = StubDesktopObserver(
            app_info={"name": "Google Chrome", "bundle_id": "com.google.Chrome", "title": ""},
        )
        observer.poll()  # first poll detects the app
        signals = observer.poll()  # second poll should have no app switch
        app_signals = [
            s
            for s in signals
            if s.metadata.get("desktop_event_type") == DesktopEventType.APP_SWITCH.value
        ]
        assert len(app_signals) == 0

    def test_detects_window_title_change(self) -> None:
        observer = StubDesktopObserver(
            app_info={"name": "VSCode", "bundle_id": "com.microsoft.VSCode", "title": "main.py"},
        )
        signals = observer.poll()
        assert len(signals) >= 1
        title_signals = [
            s
            for s in signals
            if s.metadata.get("desktop_event_type") == DesktopEventType.WINDOW_TITLE.value
        ]
        assert len(title_signals) == 1
        assert title_signals[0].metadata["window_title"] == "main.py"

    def test_detects_file_path_in_preview_title(self) -> None:
        observer = StubDesktopObserver(
            app_info={
                "name": "Preview",
                "bundle_id": "com.apple.Preview",
                "title": "paper.pdf — Edited",
            },
        )
        signals = observer.poll()
        file_signals = [
            s
            for s in signals
            if s.metadata.get("desktop_event_type") == DesktopEventType.FILE_OPENED.value
        ]
        assert len(file_signals) == 1
        assert file_signals[0].metadata["file_path"] == "paper.pdf"

    def test_detects_url_change_in_chrome(self) -> None:
        observer = StubDesktopObserver(
            app_info={"name": "Google Chrome", "title": "GitHub"},
            browser_url="https://github.com/ZajacMo/CyberColleague",
        )
        signals = observer.poll()
        url_signals = [
            s
            for s in signals
            if s.metadata.get("desktop_event_type") == DesktopEventType.URL_CHANGED.value
        ]
        assert len(url_signals) == 1
        assert url_signals[0].metadata["url"] == "https://github.com/ZajacMo/CyberColleague"

    def test_no_url_event_for_non_browser_app(self) -> None:
        observer = StubDesktopObserver(
            app_info={"name": "Terminal", "title": "zsh"},
            browser_url=None,
        )
        signals = observer.poll()
        url_signals = [
            s
            for s in signals
            if s.metadata.get("desktop_event_type") == DesktopEventType.URL_CHANGED.value
        ]
        assert len(url_signals) == 0

    def test_poll_returns_observed_signals(self) -> None:
        """poll() returns list[ObservedSignal] compatible with ObservationIngestor."""
        observer = StubDesktopObserver(
            app_info={"name": "Safari", "title": "Example"},
            browser_url="https://example.com",
        )
        signals = observer.poll()
        for signal in signals:
            assert isinstance(signal, ObservedSignal)

    def test_enable_semantic_false_does_not_call_osascript(self) -> None:
        """With enable_semantic=False, no osascript subprocess calls."""
        observer = StubDesktopObserver(
            app_info={"name": "Chrome", "title": "x"},
            enable_semantic=False,
            enable_screen_capture=False,
        )
        signals = observer.poll()
        assert observer._semantic_calls == 0
        assert observer._browser_calls == 0
        assert signals == []

    def test_timeline_accumulates_events(self) -> None:
        observer = StubDesktopObserver(
            app_info={"name": "Chrome", "title": "tab1"},
        )
        observer.poll()
        observer._stub_app_info = {"name": "VSCode", "title": "code.py"}
        observer.poll()
        timeline = observer.get_timeline()
        assert len(timeline) >= 1
        event_types = [e.event_type for e in timeline]
        assert DesktopEventType.APP_SWITCH in event_types

    def test_get_events_by_type_filters_correctly(self) -> None:
        observer = StubDesktopObserver(
            app_info={"name": "Chrome", "title": "x"},
            browser_url="https://example.com",
        )
        observer.poll()
        app_events = observer.get_events_by_type(DesktopEventType.APP_SWITCH)
        assert len(app_events) >= 1
        all_app_events = [e for e in app_events if e.event_type == DesktopEventType.APP_SWITCH]
        assert len(all_app_events) == len(app_events)

    def test_second_title_change_detected(self) -> None:
        """Title change from tab1 -> tab2 should emit WINDOW_TITLE."""
        observer = StubDesktopObserver(
            app_info={"name": "Chrome", "title": "tab1"},
        )
        observer.poll()
        observer._stub_app_info = {"name": "Chrome", "title": "tab2"}
        signals = observer.poll()
        title_signals = [
            s
            for s in signals
            if s.metadata.get("desktop_event_type") == DesktopEventType.WINDOW_TITLE.value
        ]
        assert len(title_signals) == 1
        assert title_signals[0].metadata["window_title"] == "tab2"
