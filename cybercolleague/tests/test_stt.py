"""Tests for cloud STT via OpenAI-compatible endpoint."""

from __future__ import annotations

import json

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


def test_openai_stt_identifies_desktop_client(monkeypatch, tmp_path):
    """Groq's gateway accepts an identified desktop client request."""
    audio = tmp_path / "speech.wav"
    audio.write_bytes(b"RIFF-test-audio")
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self):
            return json.dumps({"text": "剛剛記錄的是繁體字，保留 Python API"}).encode()

    def fake_urlopen(req, timeout):
        captured["request"] = req
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr("cybercolleague.voice.stt.request.urlopen", fake_urlopen)
    stt = OpenAIWhisperSTT(api_key="sk-test-key", base_url="https://example.test/v1")

    assert stt.transcribe(str(audio)) == "刚刚记录的是繁体字，保留 Python API"
    assert captured["request"].get_header("User-agent") == "CyberColleague/0.2"
    assert captured["timeout"] == 60
    payload = captured["request"].data.decode("utf-8")
    assert 'name="prompt"' in payload
    assert "请用简体中文记录中文语音" in payload


def test_default_stt_is_openai():
    """Default STT is now OpenAIWhisperSTT (cloud), configurable via .env."""
    stt = default_stt()
    assert isinstance(stt, OpenAIWhisperSTT)
