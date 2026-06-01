"""Tests for lightweight text chat adapters."""

from __future__ import annotations

import base64
import json

from cybercolleague.agent.chat import (
    ChatMessage,
    KimiChatModel,
    NullChatModel,
    default_chat_model,
)


def test_null_chat_model_returns_empty():
    """Test offline chat returns no content."""
    assert NullChatModel().reply([ChatMessage(role="user", content="hello")]) == ""


def test_default_chat_model_uses_null_without_key(monkeypatch):
    """Test default chat gracefully disables network chat without credentials."""
    monkeypatch.setattr(
        "cybercolleague.agent.chat._settings_llm_config", lambda: ("", "", "")
    )
    monkeypatch.delenv("KIMI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    assert isinstance(default_chat_model(), NullChatModel)


def test_default_chat_model_uses_kimi_with_key(monkeypatch):
    """Test Kimi credentials enable the Messages-compatible chat model."""
    monkeypatch.setattr(
        "cybercolleague.agent.chat._settings_llm_config", lambda: ("", "", "")
    )
    monkeypatch.setenv("KIMI_API_KEY", "test-key")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    model = default_chat_model()

    assert isinstance(model, KimiChatModel)
    assert model.api_key == "test-key"


def test_kimi_chat_payload_is_text_messages(monkeypatch):
    """Test Kimi chat sends Anthropic Messages text payloads without real network."""
    captured: dict[str, object] = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def read(self) -> bytes:
            return b'{"content":[{"type":"text","text":"hi back"}]}'

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        captured["headers"] = dict(request.header_items())
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr("cybercolleague.agent.chat.urlopen", fake_urlopen)
    model = KimiChatModel(
        api_key="test-key",
        base_url="https://api.kimi.com/coding",
        model="kimi-test",
        timeout=1.5,
    )

    reply = model.reply(
        [ChatMessage(role="user", content="hello")],
        system="be brief",
    )
    payload = captured["payload"]

    assert reply == "hi back"
    assert captured["url"] == "https://api.kimi.com/coding/v1/messages"
    assert captured["timeout"] == 1.5
    assert payload["model"] == "kimi-test"
    assert payload["system"] == "be brief"
    assert payload["messages"] == [{"role": "user", "content": "hello"}]
    assert "modalities" not in payload
    assert captured["headers"]["X-api-key"] == "test-key"
    assert captured["headers"]["Anthropic-version"] == "2023-06-01"


def test_kimi_chat_payload_supports_multimodal_messages(monkeypatch):
    """Test image messages use content blocks and Kimi modalities."""
    captured: dict[str, object] = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def read(self) -> bytes:
            return b'{"content":[{"type":"text","text":"seen"}]}'

    def fake_urlopen(request, timeout):
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse()

    monkeypatch.setattr("cybercolleague.agent.chat.urlopen", fake_urlopen)
    model = KimiChatModel(api_key="test-key", model="kimi-test")

    reply = model.reply(
        [
            ChatMessage(role="user", content="hello"),
            ChatMessage(role="user", content="look", image_bytes=b"png-bytes"),
        ]
    )
    payload = captured["payload"]

    assert reply == "seen"
    assert payload["modalities"] == {"input": ["text", "image"], "output": ["text"]}
    assert payload["messages"][0] == {"role": "user", "content": "hello"}
    assert payload["messages"][1]["role"] == "user"
    assert payload["messages"][1]["content"] == [
        {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": "image/png",
                "data": base64.b64encode(b"png-bytes").decode("ascii"),
            },
        },
        {"type": "text", "text": "look"},
    ]
