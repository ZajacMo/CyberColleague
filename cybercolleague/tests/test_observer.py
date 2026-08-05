"""Tests for proactive observation intake."""

from cybercolleague.context import (
    ContextSource,
    FakeObserver,
    IntakeDepth,
    ObservedSignal,
)
from cybercolleague.workflow import ObservationIngestor, WorkflowSession


class TestFakeObserver:
    """Test scripted observer behavior."""

    def test_poll_returns_all_signals_once_by_default(self):
        """Test unbatched signals are emitted in one poll."""
        observer = FakeObserver(
            [
                ObservedSignal(title="paper.pdf", uri_or_path="/work/paper.pdf"),
                {"title": "model.py", "uri_or_path": "/work/model.py"},
            ]
        )

        first = observer.poll()
        second = observer.poll()

        assert [signal.title for signal in first] == ["paper.pdf", "model.py"]
        assert second == []

    def test_poll_returns_scripted_batches(self):
        """Test batched signals are emitted one batch at a time."""
        observer = FakeObserver(
            batches=[
                [{"title": "paper.pdf", "uri_or_path": "/work/paper.pdf"}],
                [{"title": "notes.txt", "uri_or_path": "/work/notes.txt"}],
            ]
        )

        assert [signal.title for signal in observer.poll()] == ["paper.pdf"]
        assert [signal.title for signal in observer.poll()] == ["notes.txt"]
        assert observer.poll() == []


class TestObservedSignal:
    """Test observed signal serialization and inference."""

    def test_infers_source_from_path_when_missing(self):
        """Test source inference uses the observed path."""
        signal = ObservedSignal(title="paper", uri_or_path="/research/paper.pdf")

        assert signal.source == ContextSource.PDF

    def test_serialization_round_trips(self):
        """Test observed signals restore from their dict form."""
        signal = ObservedSignal(
            source=ContextSource.CODE,
            title="model.py",
            uri_or_path="/work/model.py",
            snippet="def train(): ...",
            mime_type="text/x-python",
            metadata={"app": "editor"},
        )

        restored = ObservedSignal.from_dict(signal.to_dict())

        assert restored == signal


class TestObservationIngestor:
    """Test registering observed signals into workflow session context."""

    def test_ingest_once_records_glanced_material(self):
        """Test observed work material enters session context as glanced."""
        session = WorkflowSession()
        observer = FakeObserver(
            [
                ObservedSignal(
                    title="paper.pdf",
                    uri_or_path="/research/paper.pdf",
                    snippet="Methods section visible.",
                )
            ]
        )
        ingestor = ObservationIngestor(session=session, observer=observer)

        items = ingestor.ingest_once()
        unstudied = session.context.get_unstudied_material()

        assert len(items) == 1
        assert items[0].source == ContextSource.PDF
        assert items[0].depth == IntakeDepth.GLANCED
        assert items[0].content == "Methods section visible."
        assert unstudied == items

    def test_ingest_once_deduplicates_by_path(self):
        """Test repeated observations of the same path register once."""
        session = WorkflowSession()
        observer = FakeObserver(
            batches=[
                [{"title": "paper.pdf", "uri_or_path": "/research/paper.pdf"}],
                [{"title": "paper.pdf", "uri_or_path": "/research/paper.pdf"}],
            ]
        )
        ingestor = ObservationIngestor(session=session, observer=observer)

        first = ingestor.ingest_once()
        second = ingestor.ingest_once()

        assert len(first) == 1
        assert second == []
        assert len(session.context.items) == 1
