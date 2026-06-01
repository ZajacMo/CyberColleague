"""Observer primitives for proactive workspace context intake."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from .intake import ContextSource, infer_context_source


@dataclass
class ObservedSignal:
    """Represent one raw signal captured from the user's environment."""

    source: ContextSource = ContextSource.UNKNOWN
    title: str = ""
    uri_or_path: str = ""
    snippet: str = ""
    mime_type: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.source = _coerce_source(self.source)
        if self.source == ContextSource.UNKNOWN:
            self.source = infer_context_source(
                uri_or_path=self.uri_or_path,
                title=self.title,
                mime_type=self.mime_type,
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialize this observed signal to a JSON-friendly dict."""
        return {
            "source": self.source.value,
            "title": self.title,
            "uri_or_path": self.uri_or_path,
            "snippet": self.snippet,
            "mime_type": self.mime_type,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ObservedSignal":
        """Restore an observed signal from a serialized dict."""
        return cls(
            source=_coerce_source(data.get("source")),
            title=data.get("title", ""),
            uri_or_path=data.get("uri_or_path", ""),
            snippet=data.get("snippet", ""),
            mime_type=data.get("mime_type", ""),
            metadata=data.get("metadata", {}),
        )


class Observer(ABC):
    """Poll or subscribe to the environment and yield observed signals."""

    @abstractmethod
    def poll(self) -> list[ObservedSignal]:
        """Return signals observed since the previous poll."""


class FakeObserver(Observer):
    """Drive observation with scripted signals for tests and offline development."""

    def __init__(
        self,
        signals: list[ObservedSignal | dict[str, Any]] | None = None,
        *,
        batches: list[list[ObservedSignal | dict[str, Any]]] | None = None,
    ) -> None:
        if batches is not None:
            self._batches = [
                [self._coerce_signal(signal) for signal in batch]
                for batch in batches
            ]
        else:
            self._batches = [[self._coerce_signal(signal) for signal in signals or []]]
        self._cursor = 0

    def poll(self) -> list[ObservedSignal]:
        """Return the next scripted batch of signals."""
        if self._cursor >= len(self._batches):
            return []
        batch = self._batches[self._cursor]
        self._cursor += 1
        return list(batch)

    @staticmethod
    def _coerce_signal(signal: ObservedSignal | dict[str, Any]) -> ObservedSignal:
        if isinstance(signal, ObservedSignal):
            return signal
        return ObservedSignal.from_dict(signal)


def _coerce_source(source: ContextSource | str | None) -> ContextSource:
    if isinstance(source, ContextSource):
        return source
    if source:
        return ContextSource(source)
    return ContextSource.UNKNOWN
