"""Semantic desktop event observer for macOS and Windows.

Captures structured desktop events (app switches, window titles, browser URLs,
file paths, page numbers) in addition to screen-frame diffs.  Implements the
same ``Observer`` interface as ``ScreenObserver`` so it is a drop-in replacement
for ``ObservationIngestor`` and ``ObservationScheduler``.
"""

from __future__ import annotations

import logging
import re
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from io import BytesIO
from pathlib import Path
from typing import Any, cast

from .capture_store import CaptureRecord, CaptureStore
from .intake import ContextSource
from .observer import ObservedSignal, Observer
from .ocr import TextExtractor, default_text_extractor
from .screen_observer import _fingerprint, _fingerprint_difference, _truncate
from .vision import VisionModel, default_vision_model

logger = logging.getLogger(__name__)

_DEFAULT_VISION_MODEL = object()

_WINDOWS_APP_NAMES: dict[str, str] = {
    "chrome.exe": "Google Chrome",
    "msedge.exe": "Microsoft Edge",
    "firefox.exe": "Mozilla Firefox",
    "code.exe": "Visual Studio Code",
    "winword.exe": "Microsoft Word",
    "powerpnt.exe": "Microsoft PowerPoint",
    "excel.exe": "Microsoft Excel",
    "acrobat.exe": "Adobe Acrobat",
    "acrord32.exe": "Adobe Acrobat",
    "sumatrapdf.exe": "SumatraPDF",
    "wps.exe": "WPS Office",
}

_WIN_PATH_RE = re.compile(
    r'([A-Za-z]:\\(?:[^\\/:*?"<>|\r\n]+\\)*[^\\/:*?"<>|\r\n]+\.[A-Za-z0-9]{1,10})'
)
_POSIX_PATH_RE = re.compile(r"(/(?:[^\s]+/)*[^\s]+\.\w+)")
_TITLE_FILENAME_RE = re.compile(
    r"([^\\/:\n|—-]+?\.(?:pdf|docx?|pptx?|xlsx?|csv|md|txt|py|ts|tsx|js|jsx|json|yaml|yml|"
    r"png|jpg|jpeg|gif))(?:\s+[—–-]\s+|\s*\(|\s*\[)",
    re.IGNORECASE,
)
_PREVIEW_TITLE_RE = re.compile(
    r"(.+\.(pdf|png|jpg|jpeg|gif))(?:\s*[—-]|\s*\(|$)",
    re.IGNORECASE,
)
_PAGE_NUMBER_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bpage\s+(\d{1,5})\s+(?:of|/)\s+\d{1,5}\b", re.IGNORECASE),
    re.compile(r"\bpage\s+(\d{1,5})\b", re.IGNORECASE),
    re.compile(r"第\s*(\d{1,5})\s*(?:/|页，共|页/)\s*\d{1,5}\s*页?"),
    re.compile(r"第\s*(\d{1,5})\s*页"),
    re.compile(r"\[\s*(\d{1,5})\s*/\s*\d{1,5}\s*\]"),
)


class DesktopEventType(Enum):
    """Semantic categories of desktop changes."""

    APP_SWITCH = "app_switch"
    WINDOW_TITLE = "window_title"
    FILE_OPENED = "file_opened"
    PAGE_CHANGED = "page_changed"
    URL_CHANGED = "url_changed"
    SCREEN_CHANGED = "screen_changed"
    IDLE = "idle"


@dataclass
class DesktopEvent:
    """A structured record of a semantic desktop state change."""

    event_type: DesktopEventType
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    application: str = ""
    application_bundle_id: str = ""
    window_title: str = ""
    file_path: str | None = None
    url: str | None = None
    page_number: int | None = None
    visible_summary: str = ""
    screenshot_path: str | None = None
    capture_id: str = ""
    confidence: float = 1.0

    def to_summary_line(self) -> str:
        """Human-readable one-line summary for timeline display."""
        ts = self.timestamp.strftime("%H:%M:%S") if self.timestamp else "??:??:??"
        parts = [f"[{ts}]"]
        if self.application:
            parts.append(self.application)
        if self.event_type == DesktopEventType.URL_CHANGED and self.url:
            parts.append(f"- {self.url}")
        elif self.event_type == DesktopEventType.FILE_OPENED and self.file_path:
            parts.append(f"- opened {self.file_path}")
        elif self.event_type == DesktopEventType.PAGE_CHANGED and self.page_number is not None:
            parts.append(f"- page {self.page_number}")
        elif self.event_type == DesktopEventType.APP_SWITCH:
            parts.append("- switched")
        else:
            parts.append(f"- {self.event_type.value}")
        if self.visible_summary:
            parts.append(f"({self.visible_summary[:80]})")
        return " ".join(parts)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-friendly data."""
        return {
            "event_type": self.event_type.value,
            "timestamp": self.timestamp.isoformat(),
            "application": self.application,
            "application_bundle_id": self.application_bundle_id,
            "window_title": self.window_title,
            "file_path": self.file_path,
            "url": self.url,
            "page_number": self.page_number,
            "visible_summary": self.visible_summary,
            "screenshot_path": self.screenshot_path,
            "capture_id": self.capture_id,
            "confidence": self.confidence,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DesktopEvent:
        """Restore from JSON-friendly data."""
        event_type = DesktopEventType(data.get("event_type", "screen_changed"))
        ts_str = data.get("timestamp", "")
        try:
            timestamp = datetime.fromisoformat(ts_str)
        except (ValueError, TypeError):
            timestamp = datetime.now(timezone.utc)
        return cls(
            event_type=event_type,
            timestamp=timestamp,
            application=str(data.get("application", "")),
            application_bundle_id=str(data.get("application_bundle_id", "")),
            window_title=str(data.get("window_title", "")),
            file_path=data.get("file_path") or None,
            url=data.get("url") or None,
            page_number=data.get("page_number") if data.get("page_number") is not None else None,
            visible_summary=str(data.get("visible_summary", "")),
            screenshot_path=data.get("screenshot_path") or None,
            capture_id=str(data.get("capture_id", "")),
            confidence=float(data.get("confidence", 1.0)),
        )


class DesktopObserver(Observer):
    """Observe the desktop semantically: apps, windows, URLs, files, and pages.

    Uses macOS accessibility (``osascript``) or Windows Win32 APIs (``ctypes``)
    and falls back to screen-frame diffing when semantic metadata is unavailable.
    """

    _warned_mss = False

    def __init__(
        self,
        *,
        text_extractor: TextExtractor | None = None,
        vision_model: VisionModel | None | object = _DEFAULT_VISION_MODEL,
        use_vision: bool = True,
        capture_store: CaptureStore | None = None,
        diff_threshold: float = 1.0,
        vlm_when_text_below: int = 20,
        capture_fn: Callable[[], bytes] | None = None,
        # Desktop-observer-specific parameters
        enable_semantic: bool = True,
        enable_screen_capture: bool = True,
    ) -> None:
        # Mirror ScreenObserver.__init__ for backward compat
        self.text_extractor = text_extractor or default_text_extractor()
        self._use_default_vision_model = vision_model is _DEFAULT_VISION_MODEL
        self._vision_model: VisionModel | None = (
            None if self._use_default_vision_model else cast(VisionModel | None, vision_model)
        )
        self.use_vision = use_vision
        self.capture_store = capture_store
        self.diff_threshold = diff_threshold
        self.vlm_when_text_below = vlm_when_text_below
        self.capture_fn = capture_fn
        self._previous_fingerprint: list[int] | None = None

        # Semantic tracking state
        self.enable_semantic = enable_semantic
        self.enable_screen_capture = enable_screen_capture
        self._last_app: str = ""
        self._last_window_title: str = ""
        self._last_url: str = ""
        self._last_page_number: int | None = None
        self._event_log: list[DesktopEvent] = []

    # ---- Observer contract ----

    def poll(self) -> list[ObservedSignal]:
        """Capture one observation cycle and return structured signals."""
        signals: list[ObservedSignal] = []
        events = self._poll_semantic()
        for event in events:
            signal = self._event_to_signal(event)
            if signal is not None:
                signals.append(signal)
        return signals

    # ---- Public accessors ----

    def get_timeline(self, n: int | None = None) -> list[DesktopEvent]:
        """Return recent desktop events, newest last."""
        if n is None:
            return list(self._event_log)
        return self._event_log[-n:]

    def get_events_by_type(self, event_type: DesktopEventType) -> list[DesktopEvent]:
        """Return accumulated events of a given type."""
        return [e for e in self._event_log if e.event_type == event_type]

    # ---- Semantic polling ----

    def poll_window_events(self) -> list[DesktopEvent]:
        """Poll semantic app/window/file/page changes without capturing screen frames."""
        if not self.enable_semantic:
            return []
        events = self._collect_window_events()
        self._event_log.extend(events)
        return events

    def _collect_window_events(self) -> list[DesktopEvent]:
        events: list[DesktopEvent] = []
        app_info = self._get_active_app_info()
        current_app = app_info.get("name", "")
        current_title = app_info.get("title", "")
        current_page = (
            self._extract_page_number_from_title(current_title) if current_title else None
        )

        # 1. App switch detection
        if current_app and current_app != self._last_app:
            events.append(
                DesktopEvent(
                    event_type=DesktopEventType.APP_SWITCH,
                    application=current_app,
                    application_bundle_id=app_info.get("bundle_id", ""),
                    window_title=current_title,
                    page_number=current_page,
                    confidence=1.0,
                )
            )
            self._last_app = current_app

        # 2. Window title change detection
        if current_title and current_title != self._last_window_title:
            file_path = self._extract_file_path_from_title(current_title, current_app)
            if file_path:
                events.append(
                    DesktopEvent(
                        event_type=DesktopEventType.FILE_OPENED,
                        application=current_app,
                        application_bundle_id=app_info.get("bundle_id", ""),
                        window_title=current_title,
                        file_path=file_path,
                        page_number=current_page,
                        confidence=0.8,
                    )
                )
            else:
                events.append(
                    DesktopEvent(
                        event_type=DesktopEventType.WINDOW_TITLE,
                        application=current_app,
                        application_bundle_id=app_info.get("bundle_id", ""),
                        window_title=current_title,
                        page_number=current_page,
                        confidence=1.0,
                    )
                )
            self._last_window_title = current_title

        # 3. Page change detection
        if current_page is not None and current_page > 0 and current_page != self._last_page_number:
            events.append(
                DesktopEvent(
                    event_type=DesktopEventType.PAGE_CHANGED,
                    application=current_app,
                    application_bundle_id=app_info.get("bundle_id", ""),
                    window_title=current_title,
                    file_path=self._extract_file_path_from_title(current_title, current_app)
                    if current_title
                    else None,
                    page_number=current_page,
                    confidence=0.9,
                )
            )
            self._last_page_number = current_page
        elif current_page is None:
            self._last_page_number = None

        # 4. Browser URL detection
        url = self._get_browser_url(current_app)
        if url and url != self._last_url:
            events.append(
                DesktopEvent(
                    event_type=DesktopEventType.URL_CHANGED,
                    application=current_app,
                    url=url,
                    window_title=current_title,
                    confidence=1.0,
                )
            )
            self._last_url = url
        elif not url:
            self._last_url = ""

        return events

    def _poll_semantic(self) -> list[DesktopEvent]:
        """Detect all semantic changes since last poll."""
        events: list[DesktopEvent] = []
        if self.enable_semantic:
            events.extend(self._collect_window_events())

        # Screen frame diff (always available when enabled)
        if self.enable_screen_capture:
            screen_event = self._detect_screen_change()
            if screen_event is not None:
                events.append(screen_event)

        self._event_log.extend(events)
        return events

    # ---- Cross-platform accessibility helpers ----

    def _get_active_app_info(self) -> dict[str, str]:
        """Get frontmost application name, executable/bundle ID, and window title."""
        if sys.platform == "darwin":
            return self._get_macos_active_app_info()
        if sys.platform == "win32":
            return self._get_windows_active_app_info()
        return {}

    def _get_macos_active_app_info(self) -> dict[str, str]:
        """Get frontmost application name, bundle ID, and window title via osascript."""
        script = (
            'tell application "System Events"\n'
            "    set frontApp to first application process whose frontmost is true\n"
            "    set appName to name of frontApp\n"
            "    set appBundle to bundle identifier of frontApp\n"
            "    try\n"
            "        set winTitle to name of front window of frontApp\n"
            "    on error\n"
            '        set winTitle to ""\n'
            "    end try\n"
            '    return appName & "|||" & appBundle & "|||" & winTitle\n'
            "end tell"
        )
        try:
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True,
                text=True,
                timeout=2,
            )
            if result.returncode == 0 and result.stdout.strip():
                parts = result.stdout.strip().split("|||", 2)
                return {
                    "name": parts[0].strip() if len(parts) > 0 else "",
                    "bundle_id": parts[1].strip() if len(parts) > 1 else "",
                    "title": parts[2].strip() if len(parts) > 2 else "",
                }
        except (subprocess.TimeoutExpired, FileNotFoundError, OSError) as exc:
            logger.debug("osascript app info failed: %s", exc)
        return {}

    def _get_windows_active_app_info(self) -> dict[str, str]:
        """Get foreground application name, executable name, and window title via Win32."""
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32  # type: ignore[attr-defined]
            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            hwnd = user32.GetForegroundWindow()
            if not hwnd:
                return {}

            title_len = user32.GetWindowTextLengthW(hwnd)
            title = ""
            if title_len > 0:
                buf = ctypes.create_unicode_buffer(title_len + 1)
                user32.GetWindowTextW(hwnd, buf, title_len + 1)
                title = buf.value.strip()

            pid = wintypes.DWORD(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            exe_name = ""
            exe_path = ""
            if pid.value:
                process_query_limited_info = 0x1000
                handle = kernel32.OpenProcess(process_query_limited_info, False, pid.value)
                if handle:
                    try:
                        path_len = wintypes.DWORD(1024)
                        path_buf = ctypes.create_unicode_buffer(path_len.value)
                        if kernel32.QueryFullProcessImageNameW(
                            handle, 0, path_buf, ctypes.byref(path_len)
                        ):
                            exe_path = path_buf.value
                            exe_name = Path(exe_path).name
                    finally:
                        kernel32.CloseHandle(handle)

            app_name = _normalize_windows_app_name(exe_name, exe_path)
            return {
                "name": app_name,
                "bundle_id": exe_name,
                "title": title,
            }
        except Exception as exc:  # noqa: BLE001 - semantic probe is best effort.
            logger.debug("win32 foreground window probe failed: %s", exc)
            return {}

    def _get_browser_url(self, app_name: str) -> str | None:
        """Get active tab URL from Chrome or Safari via AppleScript on macOS."""
        if sys.platform != "darwin":
            return None
        browser_scripts: dict[str, str] = {
            "Google Chrome": (
                'tell application "Google Chrome"\n'
                "    if (count of windows) > 0 then\n"
                "        get URL of active tab of front window\n"
                "    end if\n"
                "end tell"
            ),
            "Safari": (
                'tell application "Safari"\n'
                "    if (count of windows) > 0 then\n"
                "        get URL of front document\n"
                "    end if\n"
                "end tell"
            ),
        }
        script = browser_scripts.get(app_name)
        if not script:
            return None
        try:
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True,
                text=True,
                timeout=2,
            )
            if result.returncode == 0 and result.stdout.strip():
                return result.stdout.strip()
        except (subprocess.TimeoutExpired, FileNotFoundError, OSError) as exc:
            logger.debug("osascript browser URL failed for %s: %s", app_name, exc)
        return None

    def _extract_file_path_from_title(self, title: str, app_name: str) -> str | None:
        """Extract a file path or document/code filename from a window title."""
        win_match = _WIN_PATH_RE.search(title)
        if win_match:
            return win_match.group(1).strip()

        posix_match = _POSIX_PATH_RE.search(title)
        if posix_match:
            return posix_match.group(1).strip()

        if app_name == "Preview":
            preview_match = _PREVIEW_TITLE_RE.search(title)
            if preview_match:
                return preview_match.group(1).strip()

        filename_match = _TITLE_FILENAME_RE.search(title)
        if filename_match:
            return filename_match.group(1).strip()
        return None

    def _extract_page_number_from_title(self, title: str) -> int | None:
        """Extract a positive 1-based page number from common document window titles."""
        for pattern in _PAGE_NUMBER_PATTERNS:
            match = pattern.search(title)
            if match:
                try:
                    page = int(match.group(1))
                except ValueError:
                    continue
                if page > 0:
                    return page
        return None

    # ---- Screen change detection (mirrors ScreenObserver internals) ----

    def _detect_screen_change(self) -> DesktopEvent | None:
        """Capture one screen frame and detect visual changes."""
        image_bytes = self._capture_bytes()
        if not image_bytes:
            return None

        fingerprint = _fingerprint(image_bytes)
        if fingerprint is None:
            return None
        if self._previous_fingerprint is not None:
            difference = _fingerprint_difference(self._previous_fingerprint, fingerprint)
            if difference < self.diff_threshold:
                return None
        self._previous_fingerprint = fingerprint

        ocr_text = self.text_extractor.extract(image_bytes).strip()
        vision_summary = ""
        vision_model = self._get_vision_model()
        if vision_model is not None:
            vision_summary = vision_model.describe(
                image_bytes,
                prompt="简要描述这个屏幕画面里的应用和关键内容，一两句话。",
            ).text.strip()

        record = self._store_capture(
            image_bytes,
            ocr_text=ocr_text,
            vision_summary=vision_summary,
            metadata={"diff_threshold": self.diff_threshold},
        )
        visible = _truncate(vision_summary or ocr_text or "（屏幕画面，未提取到文字）")
        screenshot_path = None
        capture_id = ""
        if record is not None:
            screenshot_path = (
                str((self.capture_store.root / record.image_path).resolve())
                if self.capture_store and record.image_path
                else None
            )
            capture_id = record.id

        return DesktopEvent(
            event_type=DesktopEventType.SCREEN_CHANGED,
            visible_summary=visible,
            screenshot_path=screenshot_path,
            capture_id=capture_id,
            confidence=1.0,
        )

    # ---- Conversion: DesktopEvent -> ObservedSignal ----

    def _event_to_signal(self, event: DesktopEvent) -> ObservedSignal | None:
        """Convert a DesktopEvent into an ObservedSignal for downstream ingestion."""
        metadata: dict[str, Any] = {
            "desktop_event_type": event.event_type.value,
            "application": event.application,
            "application_bundle_id": event.application_bundle_id,
            "window_title": event.window_title,
            "file_path": event.file_path,
            "url": event.url,
            "page_number": event.page_number,
            "screenshot_path": event.screenshot_path,
            "capture_id": event.capture_id,
            "confidence": event.confidence,
        }
        signal = ObservedSignal(
            source=ContextSource.SCREEN,
            title=f"{event.event_type.value}: {event.application}"
            if event.application
            else event.event_type.value,
            uri_or_path=event.url or event.file_path or event.screenshot_path or "",
            snippet=event.to_summary_line(),
            mime_type="image/png"
            if event.event_type == DesktopEventType.SCREEN_CHANGED
            else "text/plain",
            metadata=metadata,
        )
        return signal

    # ---- Delegated screen capture (mirrors ScreenObserver) ----

    def _get_vision_model(self) -> VisionModel | None:
        if not self.use_vision:
            return None
        if self._vision_model is None and self._use_default_vision_model:
            self._vision_model = default_vision_model()
        return self._vision_model

    def _capture_bytes(self) -> bytes:
        if self.capture_fn is not None:
            try:
                return self.capture_fn()
            except Exception as exc:
                logger.warning("Injected screen capture failed; skipping frame: %s", exc)
                return b""
        return self._capture_screen()

    def _capture_screen(self) -> bytes:
        try:
            import mss
            from PIL import Image
        except Exception as exc:
            self._warn_mss_once("Screen capture dependencies are unavailable", exc)
            return b""

        try:
            with mss.mss() as screen:
                monitor = screen.monitors[1] if len(screen.monitors) > 1 else screen.monitors[0]
                shot = screen.grab(monitor)
                image = Image.frombytes("RGB", shot.size, shot.rgb)
                output = BytesIO()
                image.save(output, format="PNG")
                return output.getvalue()
        except Exception as exc:
            self._warn_mss_once("Screen capture failed", exc)
            return b""

    def _store_capture(
        self,
        image_bytes: bytes,
        *,
        ocr_text: str,
        vision_summary: str,
        metadata: dict[str, Any],
    ) -> CaptureRecord | None:
        if self.capture_store is None:
            return None
        record = CaptureRecord(
            source=ContextSource.SCREEN,
            ocr_text=ocr_text,
            vision_summary=vision_summary,
            metadata=metadata,
        )
        return self.capture_store.add(record, image_bytes=image_bytes)

    @classmethod
    def _warn_mss_once(cls, message: str, exc: Exception) -> None:
        if cls._warned_mss:
            return
        cls._warned_mss = True
        logger.warning("%s; desktop observer will skip frames: %s", message, exc)


def _normalize_windows_app_name(exe_name: str, exe_path: str = "") -> str:
    """Map common Windows executable basenames to human-readable app names."""
    if exe_name:
        mapped = _WINDOWS_APP_NAMES.get(exe_name.lower())
        if mapped:
            return mapped
        return Path(exe_name).stem
    if exe_path:
        return Path(exe_path).stem
    return ""


__all__ = [
    "DesktopEvent",
    "DesktopEventType",
    "DesktopObserver",
    "_normalize_windows_app_name",
]
