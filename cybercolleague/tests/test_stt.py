"""Tests for cloud STT via OpenAI-compatible endpoint."""

from __future__ import annotations

from cybercolleague.voice.stt import NullSTT, OpenAIWhisperSTT, default_stt


def test_null_stt_returns_empty():
    assert NullSTT().transcribe("audio.wav") == ""


def test_openai_stt_refuses_empty_key():
    stt = OpenAIWhisperSTT(api_key="")
    assert stt.transcribe("audio.wav") == ""


def test_openai_stt_injects_api_key():
    stt = OpenAIWhisperSTT(
        api_key="sk-test-key",
        base_url="https://api.groq.com/openai/v1",
        model="whisper-large-v3",
    )
    assert stt.api_key == "sk-test-key"
    assert stt.base_url == "https://api.groq.com/openai/v1"
    assert stt.model == "whisper-large-v3"


def test_default_stt_is_openai():
    """Default STT is now OpenAIWhisperSTT (cloud), configurable via .env."""
    stt = default_stt()
    assert isinstance(stt, OpenAIWhisperSTT)
