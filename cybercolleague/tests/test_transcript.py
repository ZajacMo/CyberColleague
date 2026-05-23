"""Tests for transcript manager."""

import pytest

from cybercolleague.meeting.transcript import TranscriptManager


class TestTranscriptManager:
    """Test transcript management."""

    def test_add_utterance(self):
        """Test adding utterances."""
        tm = TranscriptManager()
        entry = tm.add("Alice", "Hello")

        assert entry["speaker"] == "Alice"
        assert entry["text"] == "Hello"
        assert len(tm.get_recent()) == 1

    def test_get_recent(self):
        """Test getting recent utterances."""
        tm = TranscriptManager()
        for i in range(10):
            tm.add(f"Speaker{i}", f"Message {i}")

        recent = tm.get_recent(5)
        assert len(recent) == 5
        assert recent[-1]["text"] == "Message 9"

    def test_callback(self):
        """Test utterance callback."""
        tm = TranscriptManager()
        called_with = []

        def callback(entry):
            called_with.append(entry)

        tm.on_utterance(callback)
        tm.add("Alice", "Test")

        assert len(called_with) == 1
        assert called_with[0]["speaker"] == "Alice"

    def test_get_by_speaker(self):
        """Test filtering by speaker."""
        tm = TranscriptManager()
        tm.add("Alice", "Hello")
        tm.add("Bob", "Hi")
        tm.add("Alice", "How are you?")

        alice_msgs = tm.get_by_speaker("Alice")
        assert len(alice_msgs) == 2

    def test_to_text(self):
        """Test text export."""
        tm = TranscriptManager()
        tm.add("Alice", "Hello")
        tm.add("Bob", "Hi there")

        text = tm.to_text()
        assert "Alice: Hello" in text
        assert "Bob: Hi there" in text

        text_no_prefix = tm.to_text(speaker_prefix=False)
        assert "Hello" in text_no_prefix
        assert "Alice:" not in text_no_prefix

    def test_max_history(self):
        """Test history limit."""
        tm = TranscriptManager(max_history=5)
        for i in range(10):
            tm.add("Speaker", f"Message {i}")

        # Should only keep last 5
        all_entries = list(tm._history)
        assert len(all_entries) == 5
