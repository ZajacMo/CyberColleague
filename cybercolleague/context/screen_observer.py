"""Observer for real desktop screen capture."""

from __future__ import annotations

import logging
from collections.abc import Callable
from io import BytesIO
from typing import Any, cast

from .capture_store import CaptureRecord, CaptureStore
from .intake import ContextSource
from .observer import ObservedSignal, Observer
from .ocr import TextExtractor, default_text_extractor
from .vision import VisionModel, default_vision_model

logger = logging.getLogger(__name__)

_DEFAULT_VISION_MODEL = object()


class ScreenObserver(Observer):
    """Capture the visible screen and emit changed frames as observed signals."""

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
    ) -> None:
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

    def poll(self) -> list[ObservedSignal]:
        """Capture one screen frame and return it when it changed meaningfully."""
        image_bytes = self._capture_bytes()
        if not image_bytes:
            return []

        fingerprint = _fingerprint(image_bytes)
        if fingerprint is None:
            return []
        if self._previous_fingerprint is not None:
            difference = _fingerprint_difference(self._previous_fingerprint, fingerprint)
            if difference < self.diff_threshold:
                return []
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
        snippet = _truncate(vision_summary or ocr_text or "（屏幕画面，未提取到文字）")
        metadata: dict[str, Any] = {}
        image_path = ""
        if record is not None:
            metadata["capture_id"] = record.id
            if self.capture_store is not None and record.image_path:
                image_path = str((self.capture_store.root / record.image_path).resolve())
                metadata["image_path"] = image_path

        return [
            ObservedSignal(
                source=ContextSource.SCREEN,
                title="Screen",
                uri_or_path=image_path,
                snippet=snippet,
                mime_type="image/png",
                metadata=metadata,
            )
        ]

    def _get_vision_model(self) -> VisionModel | None:
        """Return the configured vision model, resolving the default lazily."""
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
        logger.warning("%s; screen observer will skip frames: %s", message, exc)


def _fingerprint(image_bytes: bytes) -> list[int] | None:
    try:
        from PIL import Image, ImageStat
    except Exception as exc:
        logger.warning("Pillow is unavailable; screen observer will skip frames: %s", exc)
        return None

    try:
        with Image.open(BytesIO(image_bytes)) as image:
            thumbnail = image.convert("L").resize((16, 16))
            pixels = list(thumbnail.tobytes())
            mean = ImageStat.Stat(thumbnail).mean[0]
            return [1 if pixel >= mean else 0 for pixel in pixels]
    except Exception as exc:
        logger.warning("Screen frame fingerprint failed; skipping frame: %s", exc)
        return None


def _fingerprint_difference(left: list[int], right: list[int]) -> float:
    if not left or len(left) != len(right):
        return 100.0
    changed = sum(1 for a, b in zip(left, right, strict=True) if a != b)
    return changed / len(left) * 100.0


def _truncate(text: str, limit: int = 500) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "..."
