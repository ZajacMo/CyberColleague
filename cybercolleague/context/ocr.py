"""OCR helpers for lightweight screen text extraction."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from io import BytesIO

logger = logging.getLogger(__name__)


class TextExtractor(ABC):
    """Extract text from image bytes."""

    @abstractmethod
    def extract(self, image_bytes: bytes) -> str:
        """Return text extracted from an image."""


class TesseractExtractor(TextExtractor):
    """Extract text with pytesseract when the runtime is available."""

    _warned = False

    def extract(self, image_bytes: bytes) -> str:
        """Return OCR text, or an empty string when tesseract is unavailable."""
        try:
            import pytesseract
            from PIL import Image
        except Exception as exc:
            self._warn_once("Tesseract OCR dependencies are unavailable", exc)
            return ""

        try:
            with Image.open(BytesIO(image_bytes)) as image:
                return pytesseract.image_to_string(image).strip()
        except Exception as exc:
            self._warn_once("Tesseract OCR failed", exc)
            return ""

    @classmethod
    def _warn_once(cls, message: str, exc: Exception) -> None:
        if cls._warned:
            return
        cls._warned = True
        logger.warning("%s; falling back to empty OCR text: %s", message, exc)


class NullExtractor(TextExtractor):
    """Return no OCR text."""

    def extract(self, image_bytes: bytes) -> str:
        """Return an empty string."""
        return ""


def default_text_extractor() -> TextExtractor:
    """Return a tesseract extractor when available, otherwise a null extractor."""
    try:
        import pytesseract

        pytesseract.get_tesseract_version()
    except Exception:
        return NullExtractor()
    return TesseractExtractor()
