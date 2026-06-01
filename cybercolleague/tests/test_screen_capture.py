"""Tests for screen capture observation and persistence."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from PIL import Image

from cybercolleague.context import (
    AnthropicVisionModel,
    CaptureRecord,
    CaptureStore,
    ContextSource,
    IntakeDepth,
    NullExtractor,
    NullVisionModel,
    ScreenObserver,
    TextExtractor,
    VisionSummary,
    default_text_extractor,
    default_vision_model,
)
from cybercolleague.workflow import ObservationIngestor, WorkflowSession


class FixedExtractor(TextExtractor):
    """Return fixed OCR text for deterministic tests."""

    def __init__(self, text: str) -> None:
        self.text = text

    def extract(self, image_bytes: bytes) -> str:
        """Return the configured OCR text."""
        return self.text


def png_bytes(color: str, *, marker: bool = False) -> bytes:
    """Build small PNG bytes for fake screen captures."""
    image = Image.new("RGB", (12, 12), color)
    if marker:
        image.putpixel((0, 0), (255, 255, 255))
        image.putpixel((11, 11), (0, 0, 0))
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


class TestNullExtractors:
    """Test no-op extraction implementations."""

    def test_null_extractor_returns_empty_text(self):
        """Test null OCR returns no text."""
        assert NullExtractor().extract(b"image") == ""

    def test_null_vision_model_returns_empty_summary(self):
        """Test null vision returns no text."""
        summary = NullVisionModel().describe(b"image")

        assert summary == VisionSummary(text="")

    def test_default_extractors_do_not_raise(self, monkeypatch):
        """Test default factories safely handle missing optional runtime capability."""
        monkeypatch.setattr(
            "cybercolleague.context.vision._settings_llm_config", lambda: ("", "", "")
        )
        monkeypatch.delenv("KIMI_API_KEY", raising=False)
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

        text_extractor = default_text_extractor()
        vision_model = default_vision_model()

        assert hasattr(text_extractor, "extract")
        assert isinstance(vision_model, NullVisionModel)

    def test_default_vision_model_uses_kimi_key(self, monkeypatch):
        """Test Kimi configuration enables the Messages-compatible vision model."""
        monkeypatch.setattr(
            "cybercolleague.context.vision._settings_llm_config", lambda: ("", "", "")
        )
        monkeypatch.setenv("KIMI_API_KEY", "kimi-test-key")
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

        vision_model = default_vision_model()

        assert isinstance(vision_model, AnthropicVisionModel)
        assert vision_model.api_key == "kimi-test-key"
        assert vision_model.base_url == "https://api.kimi.com/coding/v1"
        assert vision_model.model == "kimi-for-coding"

    def test_vision_payload_includes_kimi_modalities_and_image(self, monkeypatch):
        """Test vision requests include Kimi modalities and image content."""
        captured: dict[str, object] = {}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, traceback):
                return False

            def read(self) -> bytes:
                return b'{"content":[{"type":"text","text":"screen summary"}]}'

        def fake_urlopen(request, timeout):
            captured["payload"] = json.loads(request.data.decode("utf-8"))
            captured["timeout"] = timeout
            return FakeResponse()

        monkeypatch.setattr("cybercolleague.context.vision.urlopen", fake_urlopen)
        model = AnthropicVisionModel(api_key="test-key", timeout=1.5)

        summary = model.describe(b"png-bytes", prompt="Describe this.")
        payload = captured["payload"]
        content = payload["messages"][0]["content"]

        assert summary.text == "screen summary"
        assert captured["timeout"] == 1.5
        assert payload["modalities"] == {"input": ["text", "image"], "output": ["text"]}
        assert content[0]["type"] == "image"
        assert content[0]["source"]["media_type"] == "image/png"
        assert content[0]["source"]["data"]


class TestCaptureStore:
    """Test capture record persistence."""

    def test_record_serialization_round_trips(self):
        """Test capture records restore from their dict form."""
        record = CaptureRecord(
            id="abc123",
            created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            source=ContextSource.SCREEN,
            ocr_text="visible text",
            vision_summary="chart summary",
            image_path="frames/abc123.png",
            metadata={"window": "editor"},
        )

        restored = CaptureRecord.from_dict(record.to_dict())

        assert restored == record

    def test_add_persists_jsonl_and_png_then_loads(self, tmp_path: Path):
        """Test capture store writes records and frame bytes."""
        store = CaptureStore(tmp_path)
        record = CaptureRecord(id="frame1", ocr_text="hello")
        image_bytes = png_bytes("black", marker=True)

        stored = store.add(record, image_bytes=image_bytes)
        restored_store = CaptureStore(tmp_path)
        restored_store.load()

        assert stored.image_path == "frames/frame1.png"
        assert (tmp_path / "records.jsonl").exists()
        assert (tmp_path / "frames" / "frame1.png").read_bytes() == image_bytes
        assert restored_store.all() == [stored]


class TestScreenObserver:
    """Test screen observer capture, diffing, and workflow ingestion."""

    def test_poll_emits_first_frame_and_deduplicates_same_frame(self, tmp_path: Path):
        """Test unchanged frames are skipped after the first capture."""
        image = png_bytes("black", marker=True)
        store = CaptureStore(tmp_path)
        observer = ScreenObserver(
            text_extractor=FixedExtractor("Dashboard total: 42"),
            capture_store=store,
            capture_fn=lambda: image,
        )

        first = observer.poll()
        second = observer.poll()

        assert len(first) == 1
        assert second == []
        assert first[0].source == ContextSource.SCREEN
        assert first[0].snippet == "Dashboard total: 42"
        assert first[0].metadata["capture_id"] == store.all()[0].id
        assert store.all()[0].ocr_text == "Dashboard total: 42"
        assert (tmp_path / store.all()[0].image_path).exists()

    def test_ingestor_records_screen_capture_as_glanced_material(self):
        """Test screen signals enter workflow context as glanced material."""
        image = png_bytes("navy", marker=True)
        session = WorkflowSession()
        observer = ScreenObserver(
            text_extractor=FixedExtractor("IDE shows failing test output"),
            capture_fn=lambda: image,
        )
        ingestor = ObservationIngestor(session=session, observer=observer)

        items = ingestor.ingest_once()
        unstudied = session.context.get_unstudied_material()

        assert len(items) == 1
        assert items[0].source == ContextSource.SCREEN
        assert items[0].depth == IntakeDepth.GLANCED
        assert items[0].content == "IDE shows failing test output"
        assert unstudied == items
