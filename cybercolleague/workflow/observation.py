"""Bridge proactive observers into workflow session context."""

from __future__ import annotations

from dataclasses import dataclass, field

from cybercolleague.context import ContextItem, ObservedSignal, Observer

from .session import WorkflowSession


@dataclass
class ObservationIngestor:
    """Drive an observer and register new signals as glanced session material."""

    session: WorkflowSession
    observer: Observer
    _seen_keys: set[str] = field(default_factory=set, init=False)

    def ingest_once(self) -> list[ContextItem]:
        """Poll once and record unseen observed signals as glanced context."""
        items: list[ContextItem] = []
        for signal in self.observer.poll():
            key = self._signal_key(signal)
            if key in self._seen_keys:
                continue
            self._seen_keys.add(key)
            items.append(
                self.session.record_opened_resource(
                    source=signal.source,
                    title=signal.title,
                    uri_or_path=signal.uri_or_path,
                    description=signal.snippet,
                    mime_type=signal.mime_type,
                    metadata=signal.metadata,
                )
            )
        return items

    @staticmethod
    def _signal_key(signal: ObservedSignal) -> str:
        if signal.uri_or_path:
            return f"path:{signal.uri_or_path}"
        return f"signal:{signal.source.value}\x1f{signal.title}\x1f{signal.snippet}"
